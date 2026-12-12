from conftest import FakeLLM, png_bytes
from test_flow import OTHER, paper, setup_course, upload


def test_job_adds_only_new_questions(client, admin, student, fresh_db):
    FakeLLM.papers = {"A": paper("14021", OTHER)}
    FakeLLM.term_a_images.clear()
    cid = setup_course(client, admin)
    upload(client, admin, 10, "A", "14021")
    job = client.get("/admin/jobs", headers=admin).json()[0]
    assert job["status"] == "done" and job["added"] == 2 and job["skipped"] == 0

    upload(client, admin, 10, "A", "14021")  # the same booklet again
    job = client.get("/admin/jobs", headers=admin).json()[0]
    assert job["added"] == 0 and job["skipped"] == 2
    assert client.get("/admin/bank", headers=admin).json()["total"] == 2

    # the same questions in another term are new: that is what makes them "repeated"
    FakeLLM.papers = {"B": paper("14031", OTHER)}
    upload(client, admin, 200, "B", "14031")
    assert client.get("/admin/jobs", headers=admin).json()[0]["added"] == 2
    subject = client.get("/admin/subjects", headers=admin).json()[0]
    assert subject["id"] == cid and subject["pending"] == 4 and subject["terms"] == 2

    done = client.get("/admin/jobs", headers=admin).json()[0]
    assert client.post(f"/admin/jobs/{done['id']}/cancel", headers=admin).status_code == 409
    again = client.post(f"/admin/jobs/{done['id']}/retry", headers=admin).json()
    assert again["status"] == "done" and again["added"] == 0
    assert client.get("/admin/jobs", headers=student).status_code == 403


def test_failed_job_reports_the_reason(client, admin, fresh_db):
    FakeLLM.papers = {}  # the fake model has nothing to say about this file
    client.post("/admin/papers", headers=admin, files={"file": ("x.png", png_bytes(90), "image/png")})
    job = client.get("/admin/jobs", headers=admin).json()[0]
    assert job["status"] == "failed" and job["error"]
