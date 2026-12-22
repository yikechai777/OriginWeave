"""Account provisioning CLI. Passwords are read from stdin, never command arguments."""

import argparse
import asyncio
import getpass
import uuid

from sqlalchemy import delete, select, update

from opendpp.auth import hash_password
from opendpp.db import SessionLocal
from opendpp.models import Supplier
from opendpp.models.operations import AuditEvent, EmailChallenge, LoginSession, SupplierGrant, User
from opendpp.signing_client import signer_request


async def run(args):
    async with SessionLocal() as session:
        if args.command == "supplier":
            if await session.scalar(select(Supplier).where(Supplier.name == args.name)):
                raise SystemExit("A supplier with that name already exists")
            result = signer_request("/keys/create", {})
            supplier = Supplier(
                name=args.name,
                did=result["did"],
                public_key_bytes=bytes.fromhex(result["public_key_hex"]),
            )
            session.add(supplier)
            await session.flush()
            session.add(
                AuditEvent(
                    actor_name="admin-cli",
                    action="supplier_provisioned",
                    resource_id=str(supplier.id),
                    details={},
                )
            )
            await session.commit()
            print("Supplier provisioned:", supplier.id)
            return
        user = await session.scalar(select(User).where(User.username == args.username))
        if args.command == "user":
            if user is None:
                user = User(username=args.username, password_hash="", role=args.role, active=True)
                session.add(user)
                await session.flush()
            password = input() if args.stdin else getpass.getpass("Password: ")
            if len(password) < 12:
                raise SystemExit("Password must have at least 12 characters")
            user.password_hash = hash_password(password)
            user.role = args.role
            user.active = True
            await session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
            session.add(
                AuditEvent(
                    actor_name="admin-cli",
                    action="account_provisioned",
                    resource_id=str(user.id),
                    details={"role": user.role},
                )
            )
        elif args.command in ("grant", "revoke"):
            if user is None:
                raise SystemExit("User not found")
            supplier_id = uuid.UUID(args.supplier)
            if not await session.get(Supplier, supplier_id):
                raise SystemExit("Supplier not found")
            if args.command == "revoke":
                await session.execute(
                    delete(SupplierGrant).where(
                        SupplierGrant.user_id == user.id, SupplierGrant.supplier_id == supplier_id
                    )
                )
            elif not await session.get(SupplierGrant, (user.id, supplier_id)):
                session.add(SupplierGrant(user_id=user.id, supplier_id=supplier_id))
            session.add(
                AuditEvent(
                    actor_name="admin-cli",
                    action="supplier_" + args.command,
                    resource_id=str(supplier_id),
                    details={"user_id": str(user.id)},
                )
            )
        elif args.command == "disable":
            if user is None:
                raise SystemExit("User not found")
            user.active = False
            user.registration_pending = False
            await session.execute(
                update(EmailChallenge)
                .where(EmailChallenge.user_id == user.id)
                .values(consumed=True)
            )
            await session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
            session.add(
                AuditEvent(
                    actor_name="admin-cli",
                    action="account_disabled",
                    resource_id=str(user.id),
                    details={},
                )
            )
        await session.commit()


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    user = commands.add_parser("user")
    user.add_argument("username")
    user.add_argument("--role", choices=("admin", "operator", "issuer", "member"), required=True)
    user.add_argument("--stdin", action="store_true")
    grant = commands.add_parser("grant")
    grant.add_argument("username")
    grant.add_argument("supplier")
    supplier = commands.add_parser("supplier")
    supplier.add_argument("name")
    revoke = commands.add_parser("revoke")
    revoke.add_argument("username")
    revoke.add_argument("supplier")
    disable = commands.add_parser("disable")
    disable.add_argument("username")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
