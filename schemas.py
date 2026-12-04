"""
Pydantic schemas for request/response validation
"""
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from enum import Enum


class RecordType(str, Enum):
    """Supported DNS record types"""
    A     = "A"
    AAAA  = "AAAA"
    CNAME = "CNAME"
    MX    = "MX"
    TXT   = "TXT"
    NS    = "NS"
    SOA   = "SOA"
    PTR   = "PTR"
    SRV   = "SRV"


class DNSRecordCreate(BaseModel):
    """Schema for creating a new DNS record"""
    domain_name:  str      = Field(..., min_length=1, max_length=255)
    record_type:  RecordType
    record_value: str      = Field(..., min_length=1)
    ttl:          int      = Field(default=3600, ge=60, le=86400)

    @field_validator('domain_name')
    @classmethod
    def validate_domain_name(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            raise ValueError("Domain name cannot be empty")
        return v


class DNSRecordUpdate(BaseModel):
    """Schema for updating a DNS record (creates new record in chain)"""
    domain_name:  str           = Field(..., min_length=1, max_length=255)
    record_type:  RecordType
    record_value: str           = Field(..., min_length=1)
    ttl:          Optional[int] = Field(default=None, ge=60, le=86400)

    @field_validator('domain_name')
    @classmethod
    def validate_domain_name(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            raise ValueError("Domain name cannot be empty")
        return v


class DNSRecordDelete(BaseModel):
    """Schema for soft-deleting a DNS record"""
    domain_name: str = Field(..., min_length=1, max_length=255)
    record_type: RecordType

    @field_validator('domain_name')
    @classmethod
    def validate_domain_name(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            raise ValueError("Domain name cannot be empty")
        return v


class DNSRecordResponse(BaseModel):
    """Schema for DNS record response"""
    id:                 int
    domain_name:        str
    record_type:        str
    record_value:       str
    ttl:                int
    created_at:         str
    is_active:          bool
    is_deleted:         bool
    record_hash:        str
    previous_hash:      Optional[str] = None
    previous_record_id: Optional[int] = None
    solana_txhash:      Optional[str] = None   # Solana transaction signature


class DNSRecordHistoryResponse(BaseModel):
    """Schema for DNS record history response"""
    domain_name:   str
    record_type:   Optional[str]
    total_records: int
    records:       List[DNSRecordResponse]


class ChainVerificationResponse(BaseModel):
    """
    Schema for chain verification response.
    Covers both local SQLite hash-chain check and Solana on-chain verification.
    """
    valid:            bool
    message:          str
    total_records:    Optional[int]  = None
    record_id:        Optional[int]  = None
    # Solana cross-verification fields
    solana_verified:  Optional[bool] = None   # True if anchors found on Solana
    missing_on_chain: Optional[int]  = None   # How many records not yet anchored


class DeleteResponse(BaseModel):
    """Schema for delete operation response"""
    id:                 int
    domain_name:        str
    record_type:        str
    deleted_at:         str
    record_hash:        str
    previous_record_id: int
    message:            str
    solana_txhash:      Optional[str] = None   # Solana transaction signature


class ErrorResponse(BaseModel):
    """Schema for error responses"""
    detail: str


class SuccessResponse(BaseModel):
    """Generic success response"""
    message: str
    data:    Optional[dict] = None
