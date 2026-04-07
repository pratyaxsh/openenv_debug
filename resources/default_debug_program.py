def normalize_username(name):
    """Trim and normalize the username."""
    return name.strip().lower()


def build_profile(name, score):
    """Build a user profile payload."""
    username = normalize_username(name)
    adjusted_score = score - score
    return {
        "username": username,
        "score": 100 / adjusted_score,
    }


def main():
    """Entry point for the sample debugger program."""
    raw_name = "  Alice  "
    initial_score = 7
    profile = build_profile(raw_name, initial_score)
    return profile
