"""Refresh all 5 long-lived Threads access tokens (60-day lifetime) and write
the updated tokens back into GitHub Actions repository secrets via GitHub CLI (`gh`).

Requires:
- THREADS_ACCESS_TOKEN_{MA,FR,DE,ES,UK} environment variables (existing tokens)
- GH_TOKEN environment variable (fine-grained PAT with Secrets: Read and write on this repo)
"""
import os
import subprocess
import sys
import requests

ACCOUNTS = ["MA", "FR", "DE", "ES", "UK"]
REFRESH_URL = "https://graph.threads.net/refresh_access_token"


def refresh_token(token):
    resp = requests.get(
        REFRESH_URL,
        params={"grant_type": "th_refresh_token", "access_token": token},
        timeout=20,
    )
    data = resp.json()
    if resp.status_code != 200 or "access_token" not in data:
        raise RuntimeError(f"Threads refresh failed ({resp.status_code}): {data}")
    return data["access_token"], data.get("expires_in")


def update_github_secret(secret_name, secret_value):
    proc = subprocess.run(
        ["gh", "secret", "set", secret_name, "--body", secret_value],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh secret set failed for {secret_name}: {proc.stderr.strip()}")


def main():
    gh_token = os.environ.get("GH_TOKEN", "").strip()
    if not gh_token:
        print("ERROR: GH_TOKEN (GH_SECRETS_PAT secret) is not set.")
        sys.exit(1)

    results = []
    any_error = False

    for key in ACCOUNTS:
        secret_name = f"THREADS_ACCESS_TOKEN_{key}"
        current_token = os.environ.get(secret_name, "").strip()
        if not current_token:
            results.append((secret_name, "SKIPPED (not set)"))
            continue

        try:
            new_token, expires_in = refresh_token(current_token)
            update_github_secret(secret_name, new_token)
            days = round(expires_in / 86400, 1) if isinstance(expires_in, (int, float)) else 60
            results.append((secret_name, f"REFRESHED (valid ~{days} days)"))
        except Exception as exc:
            msg = str(exc)
            if "24 hours" in msg.lower():
                results.append((secret_name, "SKIPPED (token is < 24h old; will refresh next run)"))
            else:
                any_error = True
                results.append((secret_name, f"ERROR ({msg})"))

    print("=== THREADS TOKEN REFRESH SUMMARY ===")
    for name, status in results:
        print(f"  {name}: {status}")

    if any_error:
        sys.exit(1)


if __name__ == "__main__":
    main()
