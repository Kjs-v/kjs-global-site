"""The shape of config/holidays.ini: limits of the holiday file upload."""

from pydantic import BaseModel, Field


class HolidaysIni(BaseModel):
    import_max_mb: int = Field(2, ge=1, le=10)  # one Excel / CSV file
    import_max_rows: int = Field(200, ge=10, le=1000)  # holidays in one file
