from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import argparse
import csv
import io
import json
import secrets
import sqlite3
import time


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "visit_records.db"
SESSIONS = {}


USERS = {
    "zhangchen": {
        "password": "123456",
        "name": "张晨",
        "role": "rep",
        "title": "华东一区",
        "provinces": {
            "上海市": {"上海市": ["复旦大学附属中山医院", "上海交通大学医学院附属瑞金医院", "上海市第六人民医院"]},
            "江苏省": {"南京市": ["江苏省人民医院", "南京鼓楼医院"], "苏州市": ["苏州大学附属第一医院", "苏州市立医院"]},
            "浙江省": {"杭州市": ["浙江大学医学院附属第一医院", "浙江大学医学院附属第二医院"], "宁波市": ["宁波市第一医院", "宁波大学附属人民医院"]},
        },
    },
    "lina": {
        "password": "123456",
        "name": "李娜",
        "role": "rep",
        "title": "华南肿瘤线",
        "provinces": {
            "广东省": {"广州市": ["中山大学附属肿瘤医院", "广东省人民医院"], "深圳市": ["深圳市人民医院", "北京大学深圳医院"]},
            "福建省": {"福州市": ["福建医科大学附属协和医院", "福建省立医院"], "厦门市": ["厦门大学附属第一医院", "厦门大学附属中山医院"]},
        },
    },
    "wanghao": {
        "password": "123456",
        "name": "王浩",
        "role": "rep",
        "title": "华北血液线",
        "provinces": {
            "北京市": {"北京市": ["北京大学人民医院", "中国医学科学院肿瘤医院", "北京协和医院"]},
            "天津市": {"天津市": ["中国医学科学院血液病医院", "天津医科大学肿瘤医院"]},
            "山东省": {"济南市": ["山东省立医院", "山东大学齐鲁医院"], "青岛市": ["青岛大学附属医院", "青岛市市立医院"]},
        },
    },
    "admin": {
        "password": "admin123",
        "name": "管理员",
        "role": "admin",
        "title": "后台管理",
        "provinces": {},
    },
}


OPTION_DATA = {
    "keyMessage": {"HC": ["1L-DEL", "rr PTCL"], "ST": ["BC"]},
    "treatmentNeed": {
        "HC": {
            "diseaseTypes": [
                "PTCL-NOS", "AITL/TFH", "ALCL", "皮肤 T", "NK/T", "其他外周 T",
                "双表达 DLBCL", "DLBCL", "其他 B-NHL", "AML", "融合基因 AML",
                "B-ALL", "T-ALL/T 淋母", "多发性骨髓瘤", "霍奇金淋巴瘤",
                "MDS", "ITP", "其他HC疾病",
            ],
            "stages": ["一线", "二线", "后线", "一线维持"],
        },
        "ST": {
            "diseaseTypes": [
                "HR+/HER2-", "HR-/HER2+", "三阳型", "三阴型", "实体瘤", "肺癌",
                "肉瘤", "肝癌", "尿路上皮癌", "胃癌", "肠癌", "食管癌",
                "肾癌", "胰腺癌", "其他ST疾病",
            ],
            "stages": ["一线", "二线", "三线", "四线及以后", "新辅助", "辅助"],
        },
    },
}


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS visits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                username TEXT NOT NULL,
                representative TEXT NOT NULL,
                representative_area TEXT NOT NULL,
                visit_date TEXT NOT NULL,
                province TEXT NOT NULL,
                city TEXT NOT NULL,
                hospital TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                visit_path TEXT NOT NULL,
                disease_area TEXT NOT NULL,
                indication TEXT,
                key_message TEXT,
                disease_type TEXT,
                disease_stage TEXT,
                pain_point TEXT
            )
            """
        )


def row_to_dict(row):
    keys = [
        "id", "createdAt", "username", "representative", "representativeArea",
        "visitDate", "province", "city", "hospital", "customerName", "visitPath",
        "diseaseArea", "indication", "keyMessage", "diseaseType", "diseaseStage", "painPoint",
    ]
    return dict(zip(keys, row))


class VisitHandler(BaseHTTPRequestHandler):
    server_version = "VisitSystem/1.0"

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.serve_file("index.html", "text/html; charset=utf-8")
        elif parsed.path in ("/styles.css", "/app.js"):
            mime = "text/css; charset=utf-8" if parsed.path.endswith(".css") else "application/javascript; charset=utf-8"
            self.serve_file(parsed.path.lstrip("/"), mime)
        elif parsed.path == "/api/me":
            self.handle_me()
        elif parsed.path == "/api/options":
            self.send_json({"options": OPTION_DATA})
        elif parsed.path == "/api/visits":
            self.handle_get_visits()
        elif parsed.path == "/api/export":
            self.handle_export()
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            self.handle_login()
        elif parsed.path == "/api/logout":
            self.handle_logout()
        elif parsed.path == "/api/visits":
            self.handle_create_visit()
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def serve_file(self, filename, content_type):
        path = BASE_DIR / filename
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def send_json(self, payload, status=HTTPStatus.OK):
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def current_user(self):
        cookie = SimpleCookie(self.headers.get("Cookie"))
        session = cookie.get("visit_session")
        if not session:
            return None, None
        username = SESSIONS.get(session.value)
        if not username:
            return None, None
        return username, USERS.get(username)

    def require_user(self):
        username, user = self.current_user()
        if not user:
            self.send_json({"error": "未登录或登录已过期"}, HTTPStatus.UNAUTHORIZED)
            return None, None
        return username, user

    def handle_login(self):
        data = self.read_json()
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        user = USERS.get(username)
        if not user or user["password"] != password:
            self.send_json({"error": "账号或密码错误"}, HTTPStatus.UNAUTHORIZED)
            return
        token = secrets.token_urlsafe(24)
        SESSIONS[token] = username
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Set-Cookie", f"visit_session={token}; HttpOnly; SameSite=Lax; Path=/")
        body = json.dumps({"user": self.public_user(username, user)}, ensure_ascii=False).encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_logout(self):
        cookie = SimpleCookie(self.headers.get("Cookie"))
        session = cookie.get("visit_session")
        if session:
            SESSIONS.pop(session.value, None)
        self.send_response(HTTPStatus.OK)
        self.send_header("Set-Cookie", "visit_session=; Max-Age=0; Path=/")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def public_user(self, username, user):
        return {
            "username": username,
            "name": user["name"],
            "role": user["role"],
            "title": user["title"],
            "provinces": user["provinces"],
        }

    def handle_me(self):
        username, user = self.current_user()
        if not user:
            self.send_json({"user": None})
            return
        self.send_json({"user": self.public_user(username, user)})

    def handle_get_visits(self):
        username, user = self.require_user()
        if not user:
            return
        query = """
            SELECT id, created_at, username, representative, representative_area, visit_date,
                   province, city, hospital, customer_name, visit_path, disease_area,
                   indication, key_message, disease_type, disease_stage, pain_point
            FROM visits
        """
        params = []
        if user["role"] != "admin":
            query += " WHERE username = ?"
            params.append(username)
        query += " ORDER BY id DESC LIMIT 100"
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(query, params).fetchall()
        self.send_json({"visits": [row_to_dict(row) for row in rows]})

    def handle_create_visit(self):
        username, user = self.require_user()
        if not user:
            return
        if user["role"] == "admin":
            self.send_json({"error": "管理员账号不用于填写拜访记录"}, HTTPStatus.FORBIDDEN)
            return
        data = self.read_json()
        required = ["visitDate", "province", "city", "hospital", "customerName", "visitPath", "diseaseArea"]
        missing = [field for field in required if not str(data.get(field, "")).strip()]
        if data.get("visitPath") == "传递关键信息":
            missing += [field for field in ["indication", "keyMessage"] if not str(data.get(field, "")).strip()]
        elif data.get("visitPath") == "讨论疾病领域治疗需求":
            missing += [field for field in ["diseaseType", "diseaseStage", "painPoint"] if not str(data.get(field, "")).strip()]
        else:
            missing.append("visitPath")
        if missing:
            self.send_json({"error": "请完整填写必填项", "fields": missing}, HTTPStatus.BAD_REQUEST)
            return
        if not self.allowed_hospital(user, data["province"], data["city"], data["hospital"]):
            self.send_json({"error": "当前代表无权选择该医院"}, HTTPStatus.FORBIDDEN)
            return
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO visits (
                    created_at, username, representative, representative_area, visit_date,
                    province, city, hospital, customer_name, visit_path, disease_area,
                    indication, key_message, disease_type, disease_stage, pain_point
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.strftime("%Y-%m-%d %H:%M:%S"),
                    username,
                    user["name"],
                    user["title"],
                    data["visitDate"],
                    data["province"],
                    data["city"],
                    data["hospital"],
                    data["customerName"].strip(),
                    data["visitPath"],
                    data["diseaseArea"],
                    data.get("indication", ""),
                    data.get("keyMessage", ""),
                    data.get("diseaseType", ""),
                    data.get("diseaseStage", ""),
                    data.get("painPoint", ""),
                ),
            )
        self.send_json({"ok": True}, HTTPStatus.CREATED)

    def allowed_hospital(self, user, province, city, hospital):
        return hospital in user["provinces"].get(province, {}).get(city, [])

    def handle_export(self):
        username, user = self.require_user()
        if not user:
            return
        query = """
            SELECT representative, representative_area, visit_date, province, city, hospital,
                   customer_name, visit_path, disease_area, indication, key_message,
                   disease_type, disease_stage, pain_point, created_at
            FROM visits
        """
        params = []
        if user["role"] != "admin":
            query += " WHERE username = ?"
            params.append(username)
        query += " ORDER BY id DESC"
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(query, params).fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["代表", "代表区域", "拜访日期", "省份", "城市", "医院", "拜访对象姓名", "拜访路径", "疾病领域", "适应症", "传递的关键信息", "具体疾病类型", "疾病阶段", "具体痛点", "创建时间"])
        writer.writerows(rows)
        content = output.getvalue().encode("utf-8-sig")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="visit_records.csv"')
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, fmt, *args):
        return


def main():
    parser = argparse.ArgumentParser(description="Medical representative visit record system")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address, use 0.0.0.0 for LAN phone testing")
    parser.add_argument("--port", default=8788, type=int, help="HTTP port")
    args = parser.parse_args()
    init_db()
    server = ThreadingHTTPServer((args.host, args.port), VisitHandler)
    print(f"Visit system running at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
