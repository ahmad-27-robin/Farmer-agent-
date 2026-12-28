import uuid

import pytest
from httpx import AsyncClient


def account_payload(email: str, tenant_name: str) -> dict[str, str]:
    return {
        "email": email,
        "password": "correct horse battery staple 2026",
        "display_name": "Test Farmer",
        "tenant_name": tenant_name,
        "preferred_language": "en",
        "preferred_units": "local",
    }


def track_account(
    tracked: dict[str, list[uuid.UUID]], response_json: dict[str, object]
) -> None:
    tracked["users"].append(uuid.UUID(response_json["user"]["id"]))
    tracked["tenants"].append(uuid.UUID(response_json["tenant"]["id"]))


@pytest.mark.asyncio
async def test_registration_login_refresh_and_logout(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
) -> None:
    email = f"auth-{uuid.uuid4().hex}@example.com"
    payload = account_payload(email, "Auth Test Farm Workspace")

    registered = await client.post("/api/v1/auth/register", json=payload)
    assert registered.status_code == 201, registered.text
    track_account(created_accounts, registered.json())
    assert registered.json()["user"]["email"] == email
    assert registered.json()["tenant"]["role"] == "owner"
    assert registered.headers["set-cookie"].lower().find("httponly") >= 0
    assert "farmer_refresh" not in registered.json()

    duplicate = await client.post(
        "/api/v1/auth/register",
        json={**payload, "email": email.upper(), "tenant_name": "Duplicate Workspace"},
    )
    assert duplicate.status_code == 409

    first_access_token = registered.json()["access_token"]
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {first_access_token}"}
    )
    assert me.status_code == 200

    wrong_password = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "not the password"}
    )
    assert wrong_password.status_code == 401

    logged_in = await client.post(
        "/api/v1/auth/login",
        json={"email": email.upper(), "password": payload["password"]},
    )
    assert logged_in.status_code == 200, logged_in.text
    second_access_token = logged_in.json()["access_token"]
    old_refresh_token = client.cookies.get("farmer_refresh")
    assert old_refresh_token

    refreshed = await client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200, refreshed.text
    third_access_token = refreshed.json()["access_token"]
    assert third_access_token != second_access_token

    revoked_access = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {second_access_token}"}
    )
    assert revoked_access.status_code == 401

    replay = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"farmer_refresh={old_refresh_token}"},
    )
    assert replay.status_code == 401
    family_revoked_access = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {third_access_token}"}
    )
    assert family_revoked_access.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": payload["password"]},
    )
    assert new_login.status_code == 200, new_login.text
    logout_access_token = new_login.json()["access_token"]

    logged_out = await client.post("/api/v1/auth/logout")
    assert logged_out.status_code == 204
    after_logout = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {logout_access_token}"}
    )
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_farm_reads_are_scoped_to_the_authenticated_tenant(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
) -> None:
    anonymous = await client.get("/api/v1/farms")
    assert anonymous.status_code == 401

    blocked_origin = await client.post(
        "/api/v1/auth/register",
        headers={"Origin": "https://untrusted.invalid"},
        json=account_payload(f"blocked-{uuid.uuid4().hex}@example.com", "Blocked"),
    )
    assert blocked_origin.status_code == 403

    farmer_a = await client.post(
        "/api/v1/auth/register",
        json=account_payload(f"tenant-a-{uuid.uuid4().hex}@example.com", "Tenant A"),
    )
    farmer_b = await client.post(
        "/api/v1/auth/register",
        json=account_payload(f"tenant-b-{uuid.uuid4().hex}@example.com", "Tenant B"),
    )
    assert farmer_a.status_code == 201, farmer_a.text
    assert farmer_b.status_code == 201, farmer_b.text
    track_account(created_accounts, farmer_a.json())
    track_account(created_accounts, farmer_b.json())

    token_a = farmer_a.json()["access_token"]
    token_b = farmer_b.json()["access_token"]
    created_farm = await client.post(
        "/api/v1/farms",
        json={"name": "Wheat field farm", "location_label": "Multan"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert created_farm.status_code == 201, created_farm.text
    farm_id = created_farm.json()["id"]

    farmer_a_farms = await client.get(
        "/api/v1/farms", headers={"Authorization": f"Bearer {token_a}"}
    )
    farmer_b_farms = await client.get(
        "/api/v1/farms", headers={"Authorization": f"Bearer {token_b}"}
    )
    assert [farm["id"] for farm in farmer_a_farms.json()] == [farm_id]
    assert farmer_b_farms.json() == []

    cross_tenant_read = await client.get(
        f"/api/v1/farms/{farm_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert cross_tenant_read.status_code == 404
