#!/usr/bin/env python3
"""Initialize database with default roles and optional admin user."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import settings
from app.database.base import engine, async_session_maker, Base
from app.models.user import User, Role, UserRole
from app.models.microphone import ForestZone
from sqlalchemy import select
from app.core.security import get_password_hash


async def init_roles(session):
    """Create default roles."""
    default_roles = [
        {
            "name": UserRole.ADMINISTRATOR,
            "description": "Full system access",
            "permissions": {"all": True}
        },
        {
            "name": UserRole.RESEARCHER,
            "description": "Can upload, analyze, identify species",
            "permissions": {
                "recordings": ["create", "read"],
                "species": ["create", "read", "update"],
                "detections": ["read"],
                "unknown_events": ["read", "update"]
            }
        },
        {
            "name": UserRole.VIEWER,
            "description": "Read-only access",
            "permissions": {
                "recordings": ["read"],
                "species": ["read"],
                "detections": ["read"],
                "unknown_events": ["read"]
            }
        }
    ]

    for role_data in default_roles:
        result = await session.execute(select(Role).where(Role.name == role_data["name"]))
        existing = result.scalar_one_or_none()
        if not existing:
            role = Role(**role_data)
            session.add(role)
            print(f"Created role: {role_data['name']}")
        else:
            print(f"Role exists: {role_data['name']}")
    
    await session.commit()


async def create_admin_user(session, email: str, username: str, password: str):
    """Create an admin user."""
    result = await session.execute(select(User).where(User.email == email))
    existing = result.scalar_one_or_none()
    if existing:
        print(f"User {email} already exists")
        return existing

    admin_role = await session.execute(select(Role).where(Role.name == UserRole.ADMINISTRATOR))
    admin_role = admin_role.scalar_one()

    user = User(
        email=email,
        username=username,
        hashed_password=get_password_hash(password),
        full_name="Administrator",
        role_id=admin_role.id,
        is_active=True,
        is_superuser=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    print(f"Created admin user: {email}")
    return user


async def create_default_zone(session):
    """Create a default forest zone."""
    result = await session.execute(select(ForestZone).where(ForestZone.zone_id == "DEFAULT"))
    existing = result.scalar_one_or_none()
    if not existing:
        zone = ForestZone(
            zone_id="DEFAULT",
            name="Default Zone",
            description="Default monitoring zone",
            is_active=True,
        )
        session.add(zone)
        await session.commit()
        print("Created default zone")
    else:
        print("Default zone exists")


async def main():
    """Main initialization function."""
    print("Initializing database...")
    import app.models  # Ensure all models are registered with Base.metadata
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Tables created/verified")

    async with async_session_maker() as session:
        await init_roles(session)
        await create_default_zone(session)
        
        # Create admin user from environment or use defaults
        import os
        admin_email = os.getenv("ADMIN_EMAIL", "admin@wildecho.local")
        admin_username = os.getenv("ADMIN_USERNAME", "admin")
        admin_password = os.getenv("ADMIN_PASSWORD", "changeme123")
        
        await create_admin_user(session, admin_email, admin_username, admin_password)
    
    print("Database initialization complete!")


if __name__ == "__main__":
    asyncio.run(main())