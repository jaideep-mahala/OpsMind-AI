import argparse
import getpass

from app.core import security
from app.db.session import SessionLocal
from app.models import Organization
from app.services import auth

ap = argparse.ArgumentParser()
ap.add_argument("--email", required=True)
ap.add_argument("--org-id", default="default", help="'default' adopts all data created before Stage 8")
ap.add_argument("--org-name", default="Default Organization")
args = ap.parse_args()
security.assert_configured()
password = getpass.getpass("Password (min 10 chars): ")
assert len(password) >= 10, "password too short"

with SessionLocal() as db:
    if db.get(Organization, args.org_id) is None:
        db.add(Organization(id=args.org_id, name=args.org_name))
        db.commit()
    user = auth.create_user(db, args.org_id, args.email, password, "admin")
    print(f"created admin {user.email} in organization {args.org_id}")
