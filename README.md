# Smart Task Manager

Full-stack task manager: HTML/CSS/JavaScript frontend, Python Flask REST API, MySQL database.

## Run locally
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
# MySQL: CREATE DATABASE taskmanager;  then set:
export DATABASE_URL="mysql+pymysql://USER:PASSWORD@localhost/taskmanager"
export SECRET_KEY="change-me"
python app.py          # open http://127.0.0.1:5000
```
Without `DATABASE_URL` it falls back to SQLite so you can try it instantly. Tables are created automatically on first run.

## Docker
```bash
docker build -t task-manager . && docker run -p 8000:8000 -e DATABASE_URL=... -e SECRET_KEY=... task-manager
```

## API
| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/auth/register, /api/auth/login, /api/auth/logout | Session-based auth (hashed passwords) |
| GET | /api/tasks?search=&status=&priority=&category= | List and filter your tasks |
| POST | /api/tasks | Create a task |
| PUT/PATCH | /api/tasks/<id> | Update a task (PATCH with just `status` for quick status change) |
| DELETE | /api/tasks/<id> | Delete a task |
| GET | /api/dashboard/stats | Total, pending, in progress, completed, overdue, completion rate |

Each user only sees their own tasks. Overdue is calculated, not stored: `deadline < today AND status != Completed`.
