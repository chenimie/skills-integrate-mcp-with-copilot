# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- View registered participants
- Teacher-managed student registration and unregistration

## Getting Started

1. Install the dependencies:

   ```
   pip install fastapi uvicorn
   ```

2. Run the application:

   ```
   python app.py
   ```

   Configure teacher authentication before starting; see [Teacher access](#teacher-access).

3. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

## API Endpoints

| Method | Endpoint                                                          | Description                                               |
| ------ | ----------------------------------------------------------------- | --------------------------------------------------------- |
| GET    | `/activities`                                                     | Public list of activities and participant counts         |
| POST   | `/auth/login`                                                     | Log in as a teacher and receive a session cookie          |
| GET    | `/auth/status`                                                    | Check whether the current browser has a teacher session   |
| POST   | `/auth/logout`                                                    | Clear the current teacher session                        |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Register a student (teacher session required)             |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Unregister a student (teacher session required)        |

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

All data is stored in memory, which means data will be reset when the server restarts.

## Teacher access

Only authenticated teachers can register or unregister students. Students can still
view the activity list and participant emails. Teacher credentials are configured
outside the repository; do not commit passwords or session secrets.

Generate a password hash from the `src` directory, using a long, unique teacher
password:

```
python -c 'from getpass import getpass; from app import hash_teacher_password; print(hash_teacher_password(getpass("Teacher password: ")))'
```

Set the following environment variables before starting the server:

- `TEACHER_USERNAME`: the teacher login name
- `TEACHER_PASSWORD_HASH`: the hash produced by the command above
- `SESSION_SECRET`: a persistent, randomly generated secret with at least 32 bytes
- `SESSION_COOKIE_SECURE`: defaults to `true`; set to `false` only for local HTTP development

For example, generate a session secret with:

```
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Keep the session secret stable between server restarts so active sessions remain
valid. In production, set it and the teacher settings through the hosting
environment or secret manager, and serve the site over HTTPS.
If the app is running locally over plain HTTP, set
`SESSION_COOKIE_SECURE=false`; do not disable secure cookies in production.

## Tests

Run the authentication tests from the repository root:

```
python -m unittest discover -s src -p "test_*.py"
```
