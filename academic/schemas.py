from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class EnrollmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: Annotated[str, Field(pattern=r"^SV\d{3}$")]
    course_code: Annotated[str, Field(pattern=r"^INT\d{4}$")]
    semester: Annotated[str, Field(pattern=r"^\d{4}-[1-3]$")]
