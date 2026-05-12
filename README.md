# Gen AI Chatbot - Multi-WhatsApp Configuration

This repository contains the complete source code for the Gen AI Chatbot, built with Python and FastAPI, designed to integrate with WhatsApp (via Karix/Meta APIs) and MongoDB.

## Key Features
- **Multi-WhatsApp Support**: The bot is capable of supporting multiple WhatsApp numbers using the same codebase and database.
- **Intelligent Session Switching**: Automatically detects if a user messages a different configured bot number and intelligently archives the old session and starts a new one to preserve context.
- **Database Storage**: Uses MongoDB to store both active sessions and archived conversations.
- **Dockerized**: Includes Dockerfile and docker-compose.yml for easy deployment.

## Code Structure
- **app/src/main.py**: The entry point of the application.
- **app/utils/db_utils.py**: Database operations, including handling of multi-bot session switching (`handle_bot_number_switch()`, `get_user_conversation()`, `create_new_session()`).
- **app/utils/whatsapp_utils.py**: Helper functions for WhatsApp interactions, which dynamically determine URLs and payload formatting based on the receiving bot number.
- **requirements.txt**: All Python dependencies required to run the project.

## How it Works
1. **User interaction**: A user sends a message to one of the configured WhatsApp bot numbers.
2. **Webhook routing**: The Karix/Meta webhook triggers `process_karix_message()`, which extracts the destination `bot_number` from the webhook payload.
3. **Session handling**: 
   - The system checks if there is an active session for the user.
   - If the user had an active session with a different bot number, that session is archived to the `conversations` collection, and a new session is instantiated in `active_sessions`.
4. **Response**: The AI processes the query and the bot responds back using the specific bot number they contacted.

## Setup Instructions

### 1. Prerequisites
- Python 3.9+ or Docker
- MongoDB Instance
- Redis Instance (optional, depending on current implementation details)

### 2. Environment Configuration
You need to create a `.env` file in the root directory (do not commit this file to version control).
It should contain the required secrets and your multi-whatsapp config.

Example `.env` configuration:
```env
# Multi-number configuration (replace with your actual numbers and IDs)
WHATSAPP_NUMBERS_CONFIG='{"919599111507": {"phone_number_id": "556387607558105", "bot_number": "919599111507"}, "919818280073": {"phone_number_id": "498063466719485", "bot_number": "919818280073"}}'
MONGO_URI=mongodb://your_mongo_url
# Add other required API keys and secrets here...
```

### 3. Local Installation (Without Docker)
1. Create and activate a virtual environment:
   ```bash
   python -m venv myvenv
   source myvenv/bin/activate  # On Windows: myvenv\Scripts\activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the application:
   ```bash
   python app/src/main.py
   ```

### 4. Docker Installation
If you prefer running via Docker, you can simply use the provided compose file:
```bash
docker-compose up --build
```

## Monitoring & Database

- **Active Sessions**: Stored in the `active_sessions` MongoDB collection.
- **Archived/Switched Sessions**: Stored in the `conversations` MongoDB collection with a `status="switched"`.

To check an active session:
```javascript
db.active_sessions.find({user_number: "+919XXXXXXXXX"})
```
