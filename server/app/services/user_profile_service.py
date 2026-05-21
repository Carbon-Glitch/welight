from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import db as db_core
from app.models import UserSession

logger = logging.getLogger(__name__)



class InsufficientBalanceError(Exception):
    pass


async def get_or_create_user_profile(user_id: str) -> dict[str, Any]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(UserSession).where(UserSession.id == user_id))
        if record is None:
            record = UserSession(
                id=user_id,
                client_id=user_id,
                nickname="",
                gender="",
                red_packet_balance=888888.0,
            )
            session.add(record)
            await session.commit()
            logger.info("[USER_PROFILE] [INFO] user_id=%s | action=created | balance=888888", user_id)
        return {
            "nickname": record.nickname,
            "gender": record.gender,
            "red_packet_balance": record.red_packet_balance,
        }


async def update_user_profile(user_id: str, *, nickname: str | None = None, gender: str | None = None) -> dict[str, Any]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(UserSession).where(UserSession.id == user_id))
        if record is None:
            record = UserSession(
                id=user_id,
                client_id=user_id,
                nickname=nickname or "",
                gender=gender or "",
                red_packet_balance=888888.0,
            )
            session.add(record)
        else:
            if nickname is not None:
                record.nickname = nickname
            if gender is not None:
                record.gender = gender
        await session.commit()
        logger.info(
            "[USER_PROFILE] [INFO] user_id=%s | action=updated | nickname=%s | gender=%s",
            user_id,
            record.nickname,
            record.gender,
        )
        return {
            "nickname": record.nickname,
            "gender": record.gender,
            "red_packet_balance": record.red_packet_balance,
        }


async def deduct_red_packet_balance(user_id: str, amount: float) -> float:
    factory = db_core.get_session_factory()
    async with factory() as session:
        balance_after = await deduct_red_packet_balance_with_session(session, user_id, amount)
        await session.commit()
        logger.info(
            "[RED_PACKET] [INFO] user_id=%s | action=deduct | amount=%.2f | balance_after=%.2f",
            user_id,
            amount,
            balance_after,
        )
        return balance_after


async def add_red_packet_balance(user_id: str, amount: float) -> float:
    factory = db_core.get_session_factory()
    async with factory() as session:
        balance_after = await add_red_packet_balance_with_session(session, user_id, amount)
        await session.commit()
        logger.info(
            "[RED_PACKET] [INFO] user_id=%s | action=add | amount=%.2f | balance_after=%.2f",
            user_id,
            amount,
            balance_after,
        )
        return balance_after


async def deduct_red_packet_balance_with_session(session: AsyncSession, user_id: str, amount: float) -> float:
    if amount <= 0:
        raise ValueError("Amount must be positive")
    record = await session.scalar(select(UserSession).where(UserSession.id == user_id).with_for_update())
    if record is None:
        raise InsufficientBalanceError(f"User {user_id} not found")
    if record.red_packet_balance < amount:
        raise InsufficientBalanceError(
            f"Insufficient balance: {record.red_packet_balance:.2f} < {amount:.2f}"
        )
    record.red_packet_balance -= amount
    return record.red_packet_balance


async def add_red_packet_balance_with_session(session: AsyncSession, user_id: str, amount: float) -> float:
    if amount <= 0:
        raise ValueError("Amount must be positive")
    record = await session.scalar(select(UserSession).where(UserSession.id == user_id).with_for_update())
    if record is None:
        record = UserSession(
            id=user_id,
            client_id=user_id,
            nickname="",
            gender="",
            red_packet_balance=amount,
        )
        session.add(record)
        await session.flush()
        return record.red_packet_balance
    record.red_packet_balance += amount
    return record.red_packet_balance
