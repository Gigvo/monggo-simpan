"""Tests for authentication, .ac.id student detection, and RBAC."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_first_user_admin_and_academic_tier(test_client: AsyncClient) -> None:
    # First registered user becomes admin; .ac.id email triggers Mahasiswa 15 GB tier
    resp = await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "dika@mail.ugm.ac.id",
            "full_name": "Dika Lab SKJ",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["role"] == "admin"
    assert data["user"]["is_student_verified"] is True
    assert data["user"]["plan_code"] == "mahasiswa-starter"
    assert data["user"]["quota_bytes"] == 15 * (1024**3)

    # Second non-.ac.id user gets normal user role & free-trial 5 GB default
    resp2 = await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "umkm@bisnis.id",
            "full_name": "UMKM Jogja",
            "password": "StrongPassword123!",
        },
    )
    assert resp2.status_code == 201
    data2 = resp2.json()
    assert data2["user"]["role"] == "user"
    assert data2["user"]["is_student_verified"] is False
    assert data2["user"]["plan_code"] == "free-trial"
    assert data2["user"]["quota_bytes"] == 5 * (1024**3)


@pytest.mark.asyncio
async def test_duplicate_register_login_and_me(test_client: AsyncClient) -> None:
    await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@ugm.ac.id",
            "full_name": "Admin SKJ",
            "password": "StrongPassword123!",
        },
    )

    dup = await test_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@ugm.ac.id",
            "full_name": "Admin SKJ",
            "password": "StrongPassword123!",
        },
    )
    assert dup.status_code == 409

    bad_login = await test_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@ugm.ac.id", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    login = await test_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@ugm.ac.id", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@ugm.ac.id"

    unauth = await test_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert unauth.status_code == 401


@pytest.mark.asyncio
async def test_health_and_metrics_endpoints(test_client: AsyncClient) -> None:
    health = await test_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    metrics = await test_client.get("/metrics")
    assert metrics.status_code == 200
    assert "monggo_cp_health_checks_total" in metrics.text
