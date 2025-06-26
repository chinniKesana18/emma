
# Emma AI – FastAPI Backend

Emma is an AI-powered recruitment assistant. This backend is built with **FastAPI**, containerized using **Docker**, and supports integrations with Twilio, MongoDB, and Ultravox.

---

## 🚀 Features

- Conversational AI
- Interview Scheduling
- Pre-Screening
- Call Logs & Status Management
- Dashboard and Analytics
- Call Automation & Scheduling
- Reports Module
- Multi-Channel Communication (Voice, Email, SMS)
- Call Summary & Call Recording Capture
- Indian Accent English Model (Voice AI Optimization)
- Authentication & Authorization
- Project Management 
- Template Management
- User Management

---
## 📄 .env File

### MongoDB
    MONGO_URL=mongodb://mongo:27017/emma

### Twilio Configuration
    TWILIO_ACCOUNT_SID=your_twilio_account_sid
    TWILIO_AUTH_TOKEN=your_twilio_auth_token
    TWILIO_PHONE_NUMBER=+1234567890

### Ultravox Configuration
    ULTRAVOX_API_URL=https://api.ultravox.ai
    ULTRAVOX_API_KEY=your_ultravox_api_key

### Ngrok (optional - for dev tunneling)
    NGROK_URL=https://your-ngrok-url.ngrok.io
### Add your Secrey Key
    JWT_SECRET_KEY="YourKey"

### Set the Level to ERORR or INFO for Production
    LOG_LEVEL=DEBUG
    LOG_FILE=logs/app.log

## 🐳 Docker Setup

### Step 1: Build the Docker image

```bash
docker build -t emma-fastapi .
```
### Step 2: Run Docker image

```bash
docker run -d -p 8000:8000 --name emma-app emma-fastapi
```

