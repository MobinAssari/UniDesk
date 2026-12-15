"""Run inside the Compose web service. Uses a new, empty, disposable workspace."""
import sys,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import storage,main
if not storage.URL:
    raise SystemExit("PostgreSQL required")
uid=secrets.token_hex(16)
storage.initialize()
storage.provision(uid)
storage.identity.set(uid)
try:
    assert not main.list_courses()
    a=main.create_course(main.CourseIn(name="test"))
    t=main.create_task(main.TaskIn(course_id=a["id"],title="example"))
    assert main.list_tasks()[0]["id"]==t["id"]
    main.set_setting("profile_name","sample")
    assert main.get_profile()["display_name"]=="sample"
    assert not main.get_food_menu()["selections"]
    assert not main.food_registration_preview()["items"]
    print("PostgreSQL smoke test passed")
finally:
    with storage.control() as c:
        c.execute("DROP SCHEMA u_"+uid+" CASCADE")
    storage.files().rmdir()
    storage.folder().rmdir()
