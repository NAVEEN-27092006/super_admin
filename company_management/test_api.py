import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from fastapi import HTTPException
from .main import create_app, transaction, db


class Tests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:",check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        for file in ("schema.sql","seed.sql"):
            sql = Path(__file__).with_name(file).read_text().split("USE super_admin_dev;")[1]
            self.conn.executescript(sql.replace(" ON UPDATE CURRENT_TIMESTAMP","")
                                    .replace("INSERT IGNORE","INSERT OR IGNORE"))
        self.conn.execute("INSERT INTO companies(company_id,name) VALUES ('other','Other')")
        self.conn.commit()
        self.company = "demo"

        def session():
            try:
                with self.conn:
                    yield db.Store(self.conn,self.company,True)
            except sqlite3.IntegrityError:
                raise HTTPException(409,"Duplicate")

        env = patch.dict("os.environ",APP_ENV="development")
        env.start()
        self.addCleanup(env.stop)
        app = create_app(disposable=True)
        app.dependency_overrides[transaction] = session
        self.client = TestClient(app, client=("127.0.0.1", 50000))
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(self.conn.close)

    def call(self, method, path, data=None, status=200):
        response = self.client.request(method,"/api/"+path,json=data)
        self.assertEqual(response.status_code,status,response.text)
        if status != 204:
            return response.json()

    def group(self,name,op):
        return self.call("POST","groups",dict(name=name,permissions={"food":[op]}),201)["id"]

    def invite(self,groups,status=201):
        return self.call("POST","invitations",dict(email="A@example.com",groups=groups),status)

    def test_access(self):
        a,b = self.group("East","view"),self.group("West","update")
        self.call("PUT","groups/"+a,dict(name="North",permissions={"food":["view"]}))
        inv = self.invite([a])
        self.call("POST","invitations/"+inv["id"]+"/mock-accept",{"name":"Ada"})
        e = self.call("GET","employees")[0]
        path = "employees/"+e["id"]
        self.assertEqual(self.call("GET",path),e)
        self.assertEqual(self.call("GET","groups/"+a+"/members"),[e])
        changed = self.call("PUT",path+"/groups",[a,b])
        self.assertEqual(changed["effective"],{"food":["update","view"]})
        def limit(value,status=200):
            return self.call("PUT",path+"/permissions",{"restrictions":value},status)
        limit({"food":["delete"]},422)
        self.assertEqual(limit({})["effective"],{})
        self.assertEqual(limit(None)["effective"],changed["effective"])
        limit({"food":["view"]})
        self.call("PUT","groups/"+a+"/permissions",{})
        self.assertEqual(self.call("GET",path)["effective"],{})
        self.call("PUT",path,dict(name="B",email="b@example.com",status="inactive"))
        self.assertEqual(self.call("GET","dashboard")["active"],0)
        self.company="other"
        self.assertEqual(self.call("GET","employees"),[])
        self.call("GET",path,status=404)
        self.call("GET","invitations/"+inv["id"],status=404)
        self.call("DELETE","groups/"+a,status=404)
        self.invite([a],422)
        foreign=self.group("Foreign","view")
        self.company="demo"
        self.call("PUT",path+"/groups",[foreign],422)
        self.call("DELETE","groups/"+a,status=204)
        self.assertEqual(self.call("GET",path)["groups"],[b])
        self.call("DELETE",path,status=204)

    def test_invites(self):
        first=self.invite([])
        self.invite([],409)
        path="invitations/"+first["id"]
        self.call("PATCH",path,{"status":"accepted"},422)
        self.call("PATCH",path,{"status":"cancelled"})
        self.call("POST",path+"/mock-accept",{"name":"A"},409)
        second=self.invite([])
        self.conn.execute("UPDATE invitations SET expires_at='2000-01-01 00:00:00' WHERE id=?",(second["id"],))
        self.assertEqual(self.call("GET","invitations/"+second["id"])["status"],"expired")
        self.invite([])

    def test_stale_grant(self):
        key=self.group("Legacy","view")
        self.conn.execute("INSERT INTO group_permissions(company_id,group_id,resource_id,operation_id) "
                          "VALUES ('demo',?,'payments','delete')",(key,))
        self.assertEqual(self.call("GET","groups/"+key+"/permissions"),{"food":["view"]})

    def test_same_email_independent_tenants(self):
        first = self.invite([])
        self.company = "other"
        second = self.invite([])
        self.assertNotEqual(first["id"], second["id"])
        self.call("PATCH", "invitations/"+first["id"], {"status":"cancelled"}, 404)
        self.call("PATCH", "invitations/"+second["id"], {"status":"cancelled"})
        self.company = "demo"
        self.assertEqual(self.call("GET","invitations"), [first])
        self.assertEqual(self.call("GET","dashboard")["pending"], 1)

    def test_validation_settings(self):
        for data in ({"payments":["delete"]},{"fake":[]}):
            self.call("POST","permissions/validate",data,422)
        self.call("POST","groups",dict(company_id="other",name="x",permissions={}),422)
        settings=self.call("GET","settings")
        settings["name"]="Owner's Shop"
        self.call("PUT","settings",settings)
        self.assertEqual(self.call("GET","settings"),settings)
        self.call("PUT","settings",{**settings,"email":"bad"},422)

    def test_failure(self):
        self.client.app.dependency_overrides.pop(transaction)
        with patch.object(db,"connect",side_effect=OSError("secret")):
            result=self.call("GET","dashboard",status=503)
            self.assertNotIn("secret",str(result))
