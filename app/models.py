from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Float, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base

class Business(Base):
    __tablename__ = "business"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    messages = relationship("Message", back_populates="business", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="business", cascade="all, delete-orphan")
    actions = relationship("Action", back_populates="business", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "message"
    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(Integer, ForeignKey("business.id"), nullable=False)
    sender = Column(String, nullable=False)  # 'user' | 'system'
    type = Column(String, nullable=False)    # 'text' | 'file' | 'system'
    text = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    business = relationship("Business", back_populates="messages")
    document = relationship("Document", back_populates="message", uselist=False)

class Document(Base):
    __tablename__ = "document"
    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(Integer, ForeignKey("business.id"), nullable=False)
    type = Column(String, nullable=False)  # 'receipt' | 'invoice' | 'bol' | 'po' | 'other'
    storage_path = Column(String, nullable=False)
    mime = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    message_id = Column(Integer, ForeignKey("message.id"), nullable=True)

    business = relationship("Business", back_populates="documents")
    extraction = relationship("DocExtraction", back_populates="document", uselist=False)
    message = relationship("Message", back_populates="document")

class DocExtraction(Base):
    __tablename__ = "doc_extraction"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("document.id"), nullable=False)
    vendor = Column(String, nullable=True)
    date = Column(String, nullable=True)
    total = Column(Float, nullable=True)
    tax = Column(Float, nullable=True)
    currency = Column(String, nullable=True)
    ref_no = Column(String, nullable=True)
    json = Column(JSON, nullable=True)
    confidence = Column(Float, nullable=True)

    document = relationship("Document", back_populates="extraction")

class Action(Base):
    __tablename__ = "action"
    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(Integer, ForeignKey("business.id"), nullable=False)
    key = Column(String, nullable=False)    # e.g., 'report_sales'
    label = Column(String, nullable=False)  # e.g., 'Generate Sales Report'
    config_json = Column(JSON, nullable=True)

    business = relationship("Business", back_populates="actions")

class Task(Base):
    __tablename__ = "task"
    id = Column(Integer, primary_key=True, index=True)
    business_id = Column(Integer, ForeignKey("business.id"), nullable=False)
    action_key = Column(String, nullable=False)
    status = Column(String, default="open")  # open|done|error
    params_json = Column(JSON, nullable=True)
    result_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
