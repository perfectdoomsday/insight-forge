from pydantic import BaseModel, EmailStr, Field

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: EmailStr

class CleanRequest(BaseModel):
    numeric_imputation: str = Field(default="median", pattern="^(median|mean|zero|drop)$")
    categorical_imputation: str = Field(default="mode", pattern="^(mode|constant|drop)$")
    drop_duplicates: bool = True
    cap_iqr_outliers: bool = False
