from pydantic import BaseModel, Field
from typing import Optional, List


class EmployeeLoginRequest(BaseModel):
    niy: str = Field(..., description="Nomor Induk Yayasan (NIY) Pegawai/Guru")
    password: str = Field(..., description="Kata sandi akun")


class StudentLoginRequest(BaseModel):
    nis: str = Field(..., description="Nomor Induk Siswa (NIS)")
    password: str = Field(..., description="Kata sandi akun")


class ParentLoginRequest(BaseModel):
    username: str = Field(..., description="Username akun orang tua")
    password: str = Field(..., description="Kata sandi akun")


class PklLoginRequest(BaseModel):
    username: str = Field(..., description="Username atau email akun pembimbing IDUKA/PKL")
    password: str = Field(..., description="Kata sandi akun")


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, description="Refresh token string (opsional jika ada di cookie)")


class SelectRoleRequest(BaseModel):
    role_name: str = Field(..., description="Nama role yang dipilih pengguna")


class RoleDTO(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class AuthUserDTO(BaseModel):
    id: str
    full_name: str
    username: str
    user_type: str  # "employee" | "student"
    identifier: str  # NIY for employee, NIS for student
    roles: List[RoleDTO]
    profile_url: Optional[str] = None
    active_role: Optional[str] = None

    class Config:
        from_attributes = True


class AuthResponseData(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int  # in seconds
    user: AuthUserDTO


class ProfileDetailDTO(BaseModel):
    gender: Optional[str] = None
    birth_place: Optional[str] = None
    birth_date: Optional[str] = None
    address: Optional[str] = None
    RT: Optional[str] = None
    RW: Optional[str] = None
    zip_code: Optional[str] = None
    phone_number: Optional[str] = None
    description: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    portal: Optional[str] = Field(
        None,
        description="Portal akun: pegawai | siswa | orang_tua | pkl (opsional)",
    )
    identifier_or_email: str = Field(
        ..., min_length=1, description="Email terdaftar atau NIY / NIS / Username"
    )


class ResetPasswordRequest(BaseModel):
    email: Optional[str] = Field(None, description="Email atau identifier akun")
    otp_code: Optional[str] = Field(None, description="Kode OTP 6 digit dari email")
    token: Optional[str] = Field(None, description="Token reset dari link email")
    new_password: str = Field(
        ..., min_length=6, description="Kata sandi baru (minimal 6 karakter)"
    )


class ProfileResponseDTO(BaseModel):
    user_id: str
    username: str
    full_name: str
    first_name: str
    last_name: Optional[str] = None
    user_type: str  # "employee" | "student"
    identifier: str  # NIY for employee, NIS for student
    nisn: Optional[str] = None
    nik: Optional[str] = None
    email: Optional[str] = None
    profile_url: Optional[str] = None
    status: bool = True
    roles: List[RoleDTO]
    detail: Optional[ProfileDetailDTO] = None


class ProfileUpdateRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    nik: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    profile_url: Optional[str] = None
    gender: Optional[str] = None
    birth_place: Optional[str] = None
    birth_date: Optional[str] = None
    address: Optional[str] = None
    RT: Optional[str] = None
    RW: Optional[str] = None
    zip_code: Optional[str] = None
    phone_number: Optional[str] = None
    description: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    portal: Optional[str] = Field(
        None,
        description="Portal akun: pegawai | siswa | orang_tua | pkl (opsional)",
    )
    identifier_or_email: str = Field(
        ..., min_length=1, description="Email terdaftar atau NIY / NIS / Username"
    )


class ResetPasswordRequest(BaseModel):
    email: Optional[str] = Field(None, description="Email atau identifier akun")
    otp_code: Optional[str] = Field(None, description="Kode OTP 6 digit dari email")
    token: Optional[str] = Field(None, description="Token reset dari link email")
    new_password: str = Field(
        ..., min_length=6, description="Kata sandi baru (minimal 6 karakter)"
    )
