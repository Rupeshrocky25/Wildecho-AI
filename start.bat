@echo off
echo 🌿 WildEcho AI - Starting up...

REM Check if .env exists
if not exist .env (
    echo 📝 Creating .env from template...
    copy .env.example .env
    echo ⚠️  Please edit .env and set a secure SECRET_KEY before running in production!
)

REM Start with Docker Compose
echo 🐳 Starting services with Docker Compose...
docker-compose up -d

echo.
echo ✅ WildEcho AI is starting!
echo.
echo 📍 Access points:
echo    Frontend:     http://localhost:5173
echo    Backend API:  http://localhost:8000
echo    API Docs:     http://localhost:8000/api/docs
echo    WebSocket:    ws://localhost:8000/api/v1/ws
echo.
echo 🔐 Default login (after initialization):
echo    Username: admin
echo    Password: changeme123
echo    (Change these in .env with ADMIN_USERNAME/ADMIN_PASSWORD)
echo.
echo 📊 View logs:
echo    docker-compose logs -f backend
echo    docker-compose logs -f worker-audio
echo.
echo 🛑 Stop:
echo    docker-compose down
echo.
echo 🔄 Restart:
echo    docker-compose restart