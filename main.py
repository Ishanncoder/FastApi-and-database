# ============================================================
# 1. IMPORTS
# ============================================================

import os
import math

from dotenv import load_dotenv

from fastapi import FastAPI, Path, Query, Depends, HTTPException

from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import (
    Column,
    Integer,
    String,
    create_engine,
    func,
    text
)

from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from sqlalchemy.exc import IntegrityError

from pydantic import (
    BaseModel,
    Field,
    EmailStr,
    field_validator,
    model_validator,
    computed_field,
    ConfigDict
)


# ============================================================
# 2. LOAD DATABASE URL FROM .env FILE
# ============================================================

# Load environment variables from the .env file
load_dotenv()

# Read the database URL
DATABASE_URL = os.getenv("DATABASE_URL")

# Stop execution if database URL is missing
if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set in environment or .env file")


# ============================================================
# 3. CREATE DATABASE ENGINE
# ============================================================

# Engine manages the connection between Python and the database
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

# Check whether the database connection is working
with engine.connect() as conn:
    conn.execute(text("SELECT 1"))
print("Database connected successfully!")


# ============================================================
# 4. CREATE SESSION FACTORY AND BASE CLASS
# ============================================================

# SessionLocal creates a new database session whenever required
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False
)


# Every SQLAlchemy model will inherit from this Base class
class Base(DeclarativeBase):
    pass


# ============================================================
# 5. CREATE STUDENT DATABASE MODEL
# ============================================================

class StudentDB(Base):

    # Actual table name inside MySQL
    __tablename__ = "Students_record"
    # Primary key: Every student must have a unique ID
    id = Column(String(4), primary_key=True)

    # Student's personal information
    name = Column(String(70), nullable=False)

    age = Column(Integer, nullable=False)

    course = Column(String(50), nullable=False)

    marks = Column(Integer, nullable=False)

    # Email must be unique across all students
    email = Column(String(50), nullable=False, unique=True)


# Create the table if it does not already exist
Base.metadata.create_all(bind=engine)

print("Student table created successfully!")


# ============================================================
# 6. PYDANTIC SCHEMA FOR CREATING STUDENTS
# ============================================================

class StudentCreate(BaseModel):

    id: str = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Enter student ID",
        examples=["S001"]
    )

    name: str = Field(
        ...,
        description="Enter student name"
    )

    age: int = Field(
        ...,
        ge=1,
        le=120
    )

    course: str = Field(
        ...,
        max_length=50
    )

    marks: int = Field(
        ...,
        ge=0,
        le=100
    )

    email: EmailStr = Field(
        ...,
        max_length=50
    )

    # Validate the name before accepting student data
    @field_validator("name")
    @classmethod
    def validate_name(cls, value):

        # Allow only alphabets and spaces
        if value.replace(" ", "").isalpha():
            return value.title()

        raise ValueError(
            "Name must contain only letters and spaces"
        )


# ============================================================
# 7. PYDANTIC SCHEMA FOR UPDATING STUDENTS
# ============================================================

class StudentUpdate(BaseModel):

    # All fields are optional because the user may update
    # only one or a few fields instead of the entire record

    name: str | None = None

    age: int | None = Field(
        None,
        ge=1,
        le=120
    )

    course: str | None = Field(
        None,
        max_length=50
    )

    marks: int | None = Field(
        None,
        ge=0,
        le=100
    )

    email: EmailStr | None = Field(
        None,
        max_length=50
    )

    # Prevent explicitly passing null to database columns
    # that have nullable=False
    @model_validator(mode="after")
    def reject_null_values(self):

        # model_fields_set contains only fields supplied
        # by the user in the request
        for field in self.model_fields_set:

            if getattr(self, field) is None:
                raise ValueError(
                    f"{field} cannot be null"
                )

        return self

    # Apply the same name validation used during creation
    @field_validator("name")
    @classmethod
    def validate_name(cls, value):

        if value is None:
            return value

        if value.replace(" ", "").isalpha():
            return value.title()

        raise ValueError(
            "Name must contain only letters and spaces"
        )


# ============================================================
# 8. PYDANTIC SCHEMA FOR API RESPONSE
# ============================================================

class StudentResponse(StudentCreate):

    # Allows Pydantic to read values directly from
    # SQLAlchemy model objects
    model_config = ConfigDict(from_attributes=True)

    # Automatically calculate grade using student marks
    # No need to store grade separately in the database
    @computed_field
    @property
    def grade(self) -> str:

        if self.marks >= 90:
            return "A"

        elif self.marks >= 75:
            return "B"

        elif self.marks >= 60:
            return "C"

        elif self.marks >= 40:
            return "D"

        else:
            return "E"


# Response schema for the GET ALL endpoint
class StudentListResponse(BaseModel):

    page: int
    limit: int
    total_students: int
    total_pages: int

    students: list[StudentResponse]


# ============================================================
# 9. DATABASE DEPENDENCY
# ============================================================

def get_db():

    # Create a new database session for each request
    db = SessionLocal()

    try:
        yield db

    finally:
        # Always close the session after request completion
        db.close()


# ============================================================
# 10. CREATE FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="Student Management API",
    description="API for managing student records",
    version="1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)
# ============================================================
# 11. GET STUDENT BY ID
# ============================================================

@app.get(
    "/student/{student_id}",
    response_model=StudentResponse,
    tags=["GET ROUTE"]
)

def get_student(

    student_id: str = Path(
        ...,
        description="Enter student ID",
        examples=["S001"]
    ),

    db: Session = Depends(get_db)
):

    # Search student using primary key
    student = db.get(StudentDB, student_id)

    # Return 404 if student does not exist
    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    return student


# ============================================================
# 12. CREATE A NEW STUDENT
# ============================================================

@app.post(
    "/create",
    status_code=201,
    response_model=StudentResponse,
    tags=["POST ROUTE"]
)

def create(

    student: StudentCreate,

    db: Session = Depends(get_db)
):

    # Check whether student ID already exists
    if db.get(StudentDB, student.id):

        raise HTTPException(
            status_code=409,
            detail="Student ID already exists"
        )

    # Check whether email is already registered
    email_exists = db.query(StudentDB).filter(
        StudentDB.email == student.email
    ).first()

    if email_exists:

        raise HTTPException(
            status_code=409,
            detail="Email already exists"
        )

    # Convert Pydantic object into a dictionary
    # and create a SQLAlchemy model object
    new_student = StudentDB(
        **student.model_dump()
    )

    try:

        # Add student to the database session
        db.add(new_student)

        # Permanently save changes to the database
        db.commit()

        # Refresh object to get the latest database values
        db.refresh(new_student)

    except IntegrityError:

        # Undo failed transaction
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Student ID or email already exists"
        )

    return new_student


# ============================================================
# 13. UPDATE EXISTING STUDENT
# ============================================================

@app.put(
    "/update/{student_id}",
    response_model=StudentResponse,
    tags=["PUT ROUTE"]
)

def update(

    student: StudentUpdate,

    student_id: str = Path(
        ...,
        description="Enter student ID",
        examples=["S001"]
    ),

    db: Session = Depends(get_db)
):

    # Find student using primary key
    existing = db.get(StudentDB, student_id)

    if existing is None:

        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    # Convert Pydantic object into dictionary
    # exclude_unset=True removes fields not provided
    # by the user in the request
    updated = student.model_dump(
        exclude_unset=True
    )

    # Check duplicate email only if email is being updated
    if "email" in updated:

        duplicate = db.query(StudentDB).filter(
            StudentDB.email == updated["email"],
            StudentDB.id != student_id
        ).first()

        if duplicate:

            raise HTTPException(
                status_code=409,
                detail="Email already belongs to another student"
            )

    # Update only the fields provided by the user
    for key, value in updated.items():

        setattr(existing, key, value)

    try:

        # Save updated information
        db.commit()

        # Refresh object with latest database values
        db.refresh(existing)

    except IntegrityError:

        # Rollback if database constraint is violated
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Database constraint violation"
        )

    return existing


# ============================================================
# 14. DELETE STUDENT
# ============================================================

@app.delete(
    "/delete/{student_id}",
    tags=["DELETE ROUTE"]
)

def delete(

    student_id: str = Path(
        ...,
        description="Enter the ID of the student"
    ),

    db: Session = Depends(get_db)
):

    # Search student by ID
    student = db.get(StudentDB, student_id)

    # Check whether student exists
    if student is None:

        raise HTTPException(
            status_code=404,
            detail="Student doesn't exist"
        )

    try:

        # Mark student for deletion
        db.delete(student)

        # Permanently delete from database
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to delete student"
        )

    return {
        "message": "Student deleted successfully"
    }


# ============================================================
# 15. GET ALL STUDENTS
#     FILTER + SORT + PAGINATION
# ============================================================

# Allowed sorting fields
SORT_FILTERS = ["name", "age", "marks"]

# Allowed sorting orders
ORDER_FILTERS = ["asc", "desc"]


@app.get(
    "/Students",
    response_model=StudentListResponse,
    tags=["GET ROUTE"]
)

def get_all(

    # Filter students using course name
    course: str | None = Query(
        None,
        description="Enter course name to filter students"
    ),

    # Select the column on which sorting should happen
    sort_by: str | None = Query(
        None,
        description="Sort by marks, age or name",
        examples=["marks"]
    ),

    # Select ascending or descending order
    order: str = Query(
        "asc",
        description="Choose asc or desc"
    ),

    # Page number must be at least 1
    page: int = Query(
        1,
        ge=1,
        description="Enter page number"
    ),

    # Number of students displayed per page
    limit: int = Query(
        3,
        ge=2,
        le=50,
        description="Number of students per page"
    ),

    db: Session = Depends(get_db)
):

    # Normalize user input to avoid case/space issues
    if sort_by is not None:
        sort_by = sort_by.strip().lower()

    order = order.strip().lower()

    # Validate sorting column
    if sort_by is not None and sort_by not in SORT_FILTERS:

        raise HTTPException(
            status_code=400,
            detail="Please choose a valid sorting field"
        )

    # Validate sorting order
    if order not in ORDER_FILTERS:

        raise HTTPException(
            status_code=400,
            detail="Choose asc or desc"
        )

    # Start building SQLAlchemy query
    query = db.query(StudentDB)

    # --------------------------------------------------------
    # A. FILTERING
    # --------------------------------------------------------

    if course:

        # Remove surrounding spaces and ignore case
        course = course.strip()

        query = query.filter(
            func.lower(StudentDB.course) == course.lower()
        )

    # Count total students AFTER applying filters
    # This count is used for pagination information
    total_students = query.count()

    # --------------------------------------------------------
    # B. SORTING
    # --------------------------------------------------------

    if sort_by:

        # Dynamically select the requested database column
        # Safe because sort_by is checked against SORT_FILTERS
        column = getattr(StudentDB, sort_by)

        if order == "desc":

            # Descending order + ID as secondary sorting
            query = query.order_by(
                column.desc(),
                StudentDB.id.asc()
            )

        else:

            # Ascending order + ID as secondary sorting
            query = query.order_by(
                column.asc(),
                StudentDB.id.asc()
            )

    else:

        # Default sorting when user doesn't specify a column
        query = query.order_by(StudentDB.id.asc())

    # --------------------------------------------------------
    # C. PAGINATION
    # --------------------------------------------------------

    # Calculate the number of records to skip
    # Page 1: skip 0 records
    # Page 2: skip limit records
    # Page 3: skip 2 * limit records
    start = (page - 1) * limit

    # Calculate total number of pages
    total_pages = math.ceil(
        total_students / limit
    )

    # Fetch only the records belonging to requested page
    students = query.offset(start).limit(limit).all()

    # --------------------------------------------------------
    # D. RETURN RESPONSE
    # --------------------------------------------------------

    return {
        "page": page,
        "limit": limit,
        "total_students": total_students,
        "total_pages": total_pages,
        "students": students
    }