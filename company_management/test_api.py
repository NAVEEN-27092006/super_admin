import sqlite3
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from fastapi import HTTPException
from .main import create_app, transaction, db
from .migrate import additions


class Tests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:",check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        for file in ("schema.sql","seed.sql"):
            sql = Path(__file__).with_name(file).read_text().split("USE super_admin_dev;")[1]
            self.conn.executescript(sql.replace(" ON UPDATE CURRENT_TIMESTAMP","")
                                    .replace("INSERT IGNORE","INSERT OR IGNORE"))
        for statement in additions():
            self.conn.execute(statement.replace("ADD COLUMN IF NOT EXISTS","ADD COLUMN"))
        self.conn.execute("INSERT INTO companies(company_id,name) VALUES ('other','Other')")
        fixture = json.loads(Path(__file__).with_name("resources.json").read_text())
        self.conn.execute("UPDATE companies SET approved_operations=?", (json.dumps(fixture["resources"]),))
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

    def test_employee_session(self):
        from contextlib import contextmanager
        from collections import deque
        from . import auth

        @contextmanager
        def database():
            with self.conn:
                yield db.Store(self.conn,None,True)

        group = self.group("Readers","view")
        invitation = self.invite([group])
        token = "a"*43
        self.conn.execute("UPDATE invitations SET invite_token_hash=? WHERE id=?",
                          (auth.digest(token),invitation["id"]))
        self.conn.commit()
        client = TestClient(create_app())
        login = "/api/employee/login"
        dashboard = "/api/employee/dashboard"
        check = "/api/employee/operations/food.view"
        credentials = {"email":"a@example.com","password":"Unique employee password"}
        with patch.object(auth,"database",database), patch.object(auth,"attempts",deque()):
            self.assertEqual(client.post(login,json=credentials).status_code,401)
            accepted = client.post("/api/invitations/accept",json={
                "token":token,"full_name":"Ada","password":credentials["password"]})
            self.assertEqual(accepted.status_code,200,accepted.text)
            self.assertEqual(client.post(login,json=dict(credentials,password="wrong")).status_code,401)
            self.assertEqual(client.post(login,json=dict(credentials,company="Other")).status_code,401)
            reply = client.post(login,json=credentials)
            self.assertEqual(reply.status_code,200,reply.text)
            self.assertIn("HttpOnly",reply.headers["set-cookie"])
            cookie = client.cookies.get(auth.cookie())
            for page in ("dashboard","employees","settings","groups","invitations","monitoring","auth/session"):
                self.assertEqual(client.get("/api/"+page).status_code,401)
            self.assertEqual(client.post("/api/groups",json={"name":"Other"}).status_code,401)
            employee = self.call("GET","employees")[0]
            path = "employees/"+employee["id"]
            self.call("PUT",path+"/permissions",{"restrictions":{}})
            self.assertEqual(client.get(check).status_code,403)
            self.call("PUT",path+"/permissions",{"restrictions":{"food":["view"]}})
            self.assertEqual(client.get(dashboard).json()["operations"],["food.view"])
            self.assertEqual(client.get(check).status_code,200)
            self.assertEqual(client.get("/api/employee/operations/food.delete").status_code,403)
            self.call("PUT",path+"/groups",[])
            self.assertEqual(client.get(check).status_code,403)
            self.call("PUT",path+"/groups",[group])
            self.assertEqual(client.get(check).status_code,200)
            with patch.object(auth,"TTL",0):
                self.assertEqual(client.get(dashboard).status_code,401)
            self.assertEqual(client.post("/api/employee/logout").status_code,204)
            self.assertEqual(client.get(dashboard,headers={"Authorization":"Bearer "+cookie}).status_code,401)
            self.assertEqual(client.post(login,json=credentials).status_code,200)
            self.call("PUT",path,dict(name="Ada",email=credentials["email"],status="inactive"))
            self.assertEqual(client.get(dashboard).status_code,401)
            self.assertEqual(client.post(login,json=credentials).status_code,401)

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
        self.assertEqual(changed["effective"],{})
        def limit(value,status=200):
            return self.call("PUT",path+"/permissions",{"restrictions":value},status)
        limit({"food":["delete"]},422)
        self.assertEqual(self.call("PUT",path+"/permissions",{"operation_ids":["food.view"]})
                         ["effective_operation_ids"],["food.view"])
        self.call("PUT",path+"/permissions",{"operation_ids":["food.delete"]},422)
        self.assertEqual(limit({"food":["update","view"]})["effective_operation_ids"],
                         ["food.update","food.view"])
        self.assertEqual(limit({})["effective"],{})
        unrestricted = limit(None)
        self.assertIsNone(unrestricted["restrictions"])
        self.assertEqual(unrestricted["effective"],{"food":["update","view"]})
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

    def test_http_catalog(self):
        op = "GET /api/v1.2/items/{item.id}"
        long_op = "POST /api/" + "a"*90
        catalog = {"store.v2":[op,long_op]}
        self.conn.execute("UPDATE companies SET approved_operations=? WHERE company_id='demo'",
                          (json.dumps(catalog),))
        self.assertEqual(self.call("GET","resources")["resources"],catalog)
        group = self.call("POST","groups",{"name":"HTTP","operation_ids":[
            "store.v2."+op, "store.v2."+long_op]},201)
        self.assertEqual(self.call("GET","groups/"+group["id"])["permissions"],catalog)
        self.conn.execute("UPDATE companies SET approved_operations=NULL WHERE company_id='demo'")
        self.assertEqual(self.call("GET","resources")["resources"],{})
        self.assertEqual(self.call("GET","groups/"+group["id"])["permissions"],{})

    def test_business_execution(self):
        from contextlib import contextmanager
        from . import auth, business

        @contextmanager
        def database():
            with self.conn:
                yield db.Store(self.conn,None,True)

        op = "GET /api/v1.2/orders/{id}"
        self.conn.execute("UPDATE companies SET approved_operations=? WHERE company_id='demo'",
                          (json.dumps({"orders":[op,"POST /api/orders"]}),))
        group = self.call("POST","groups",dict(name="View",permissions={"orders":[op]}),201)
        inv = self.invite([group["id"]])
        self.call("POST","invitations/"+inv["id"]+"/mock-accept",{"name":"Reader"})
        person, = self.call("GET","employees")
        path = "employees/"+person["id"]+"/permissions"
        endpoint = dict(id="one",method="GET",path=op.split(" ")[1],application_id="demo",
                        request_schema={},query_parameters=["q"],path_parameters=["id"])
        rows = [endpoint,dict(endpoint,id="other",application_id="other"),
                dict(endpoint,id="pending",status="pending"),
                dict(endpoint,id="write",method="POST",path="/api/orders")]
        payload = dict(path_parameters={"id":42},query_parameters={"q":"x"},request_body=None)
        client = TestClient(create_app())
        listing = "/api/business/operations"
        execute = "/api/business/execute/"
        self.assertEqual(client.get(listing).status_code,401)
        with patch.object(auth,"database",database), patch.object(auth,"owner",return_value="demo"), \
                patch.object(business,"connector") as remote:
            remote.side_effect = lambda method,url,*args: rows if method=="GET" else {"ok":True}
            self.assertEqual([r["id"] for r in client.get(listing).json()],["one","write"])
            remote.assert_called_with("GET","/api/endpoints/demo?status=approved")
            for key in ("other","pending","unknown"):
                self.assertEqual(client.post(execute+key,json=payload).status_code,403)
            self.assertEqual(client.post(execute+"one",json={"company_id":"other"}).status_code,422)
            self.assertEqual(client.post(execute+"write",json=payload).status_code,200)
            with database() as store:
                store.company="demo"
                business.employee_auth.record(store,person["id"],"login","emp_test")
            client.cookies.set(auth.cookie(),"emp_test")
            self.assertEqual(client.get(listing).json(),[])
            self.call("PUT",path,{"restrictions":None})
            self.assertEqual([r["id"] for r in client.get(listing).json()],["one"])
            self.assertEqual(client.post(execute+"write",json=payload).status_code,403)
            self.assertEqual(client.post(execute+"one",json=payload).json(),{"ok":True})
            remote.assert_called_with("POST","/api/connector/execute/one",payload)
            self.call("PUT",path,{"restrictions":{}})
            self.assertEqual(client.post(execute+"one",json=payload).status_code,403)
            self.assertEqual(sum(c.args[0]=="POST" for c in remote.call_args_list),2)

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

    def test_invite_token_and_monitoring(self):
        from contextlib import contextmanager
        from . import auth, mail
        from .service import now

        @contextmanager
        def database():
            with self.conn:
                yield db.Store(self.conn,None,True)

        original=self.client
        self.client=TestClient(create_app())
        self.client.app.dependency_overrides.update(original.app.dependency_overrides)
        self.client.app.dependency_overrides[auth.owner]=lambda:self.company
        with patch.object(auth,"database",database), patch.object(mail,"app_url",return_value="https://app.example"), \
                patch.object(mail,"deliver") as delivery:
            gid=self.group("Operations","view")
            invitation=self.invite([gid])
            email,raw,purpose=delivery.call_args.args
            self.assertEqual((email,purpose),("a@example.com","accept-invite"))
            self.assertEqual(invitation.pop("invite_link"),"https://app.example/#/accept-invite?token="+raw)
            self.assertNotIn(raw,str(invitation))
            self.assertEqual(self.call("GET","invitations"),[invitation])
            self.assertEqual(self.conn.execute("SELECT invite_token_hash FROM invitations").fetchone()[0],
                             auth.digest(raw))
            data=dict(token=raw,full_name="New Member",password="TestOnly-123456")
            route="invitations/accept"
            self.call("POST",route,{**data,"token":"x"*43},400)
            self.call("POST",route,data)
            self.call("POST",route,data,400)
            person,=self.call("GET","employees")
            self.assertEqual(person["groups"],[gid])
            self.assertEqual(person["status"],"active")
            self.assertNotIn("password_hash",person)
            row=self.conn.execute("SELECT salt,password_hash FROM employees").fetchone()
            self.assertEqual(auth.derive(data["password"],row["salt"]),row["password_hash"])
            self.assertEqual(self.call("GET","invitations")[0]["status"],"accepted")
            query=f"monitoring?employee={person['id']}&group={gid}&action=accept&status=success&date={now().date()}"
            event,=self.call("GET",query)
            self.assertEqual(event["operation_id"],"invitations.accept")
            self.assertNotIn(raw,str(event))
            self.company="other"
            self.assertEqual(self.call("GET","monitoring"),[])
            self.company="demo"
            for reason in ("cancelled","expired"):
                inv=self.call("POST","invitations",dict(email=reason+"@example.com",groups=[]),201)
                data["token"]=delivery.call_args.args[1]
                if reason=="cancelled":
                    self.call("PATCH","invitations/"+inv["id"],{"status":"cancelled"})
                else:
                    self.conn.execute("UPDATE invitations SET expires_at='2000-01-01' WHERE id=?",(inv["id"],))
                self.call("POST",route,data,400)
            self.assertEqual(len(self.call("GET","employees")),1)

    def test_stale_grant(self):
        key=self.group("Legacy","view")
        self.conn.execute("INSERT INTO group_permissions(company_id,group_id,resource_id,operation_id) "
                          "VALUES ('demo',?,'payments','delete')",(key,))
        self.assertEqual(self.call("GET","groups/"+key+"/permissions"),{"food":["view"]})

    def test_starter_contract(self):
        from . import seed_v2
        if not seed_v2.DEFAULT.exists():
            self.skipTest("Sibling starter not installed")
        for company in seed_v2.COMPANIES:
            self.company=company
            seed_v2.seed(db.Store(self.conn,company,True),seed_v2.DEFAULT)
            approved=set(self.call("GET","resources")["operation_ids"])
            self.assertTrue(approved)
            groups={g["id"]:set(g["operation_ids"]) for g in self.call("GET","groups")}
            self.assertEqual(len(self.call("GET","invitations")),1)
            for employee in self.call("GET","employees"):
                union=set().union(*(groups[g] for g in employee["groups"]))
                expected=approved if employee["is_owner"] else approved & union & set(employee["operation_ids"])
                self.assertEqual(set(employee["effective_operation_ids"]),expected)
            self.conn.execute("UPDATE employees SET status='inactive' WHERE company_id=?",(company,))
            self.assertTrue(all(not e["effective"] for e in self.call("GET","employees")))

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
