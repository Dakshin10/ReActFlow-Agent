import json

import os

from schemas.user_profile import UserProfile

# ---------------------------------------------------
# PROFILE FILE
# ---------------------------------------------------

PROFILE_PATH = "memory/user_profile.json"

# ---------------------------------------------------
# LOAD PROFILE
# ---------------------------------------------------

def load_profile():
    if not os.path.exists(PROFILE_PATH):
        return UserProfile()
    try:
        with open(PROFILE_PATH, "r") as f:
            data = json.load(f)
        return UserProfile(**data)
    except Exception:
        return UserProfile()

# ---------------------------------------------------
# SAVE PROFILE
# ---------------------------------------------------

def save_profile(profile: UserProfile):

    with open(

        PROFILE_PATH,

        "w"
    ) as f:

        json.dump(

            profile.dict(),

            f,

            indent=4
        )