# Truliv WhatsApp AI Bot

A sophisticated WhatsApp AI chatbot built for Truliv that converts qualified leads into bookings, pre-bookings, or site visits. The bot uses Groq's LLM for intelligent responses and integrates with Gallabox for WhatsApp messaging.

## 🚀 Features

- **AI-Powered Conversations**: Uses Groq's Llama 3.3 70B model for natural, context-aware responses
- **Persistent Memory**: Stores conversation history per user in SQLite database
- **Truliv-Specific Training**: Trained on Truliv's business rules, conversation flows, and sales techniques
- **WhatsApp Integration**: Seamless integration with Gallabox WhatsApp Business API
- **Organized Codebase**: Clean, modular architecture for easy maintenance
- **Per-User Context**: Each user has their own conversation history

## 📁 Project Structure

```
Bot-test/
├── src/                    # Main source code
│   ├── core/               # Core chatbot logic
│   │   ├── chatbot.py      # Groq AI chatbot with memory
│   │   └── whatsapp_bot.py # Integrated WhatsApp bot
│   ├── api/                # API clients
│   │   └── gallabox_client.py  # Gallabox API wrapper
│   ├── memory/             # Conversation memory
│   │   └── conversation_memory.py  # SQLite-based memory
│   └── app.py              # Flask webhook server
├── scripts/                # Utility scripts
│   ├── create_webhook.py   # Webhook management
│   └── send_test_message.py # Test message sender
├── config/                 # Configuration
│   └── config.py           # Centralized config
├── data/                   # Training data
│   └── training_data.py    # Truliv training data
├── storage/                # Data storage
│   └── conversations.db    # SQLite database (auto-created)
├── requirements.txt        # Python dependencies
└── .env                    # Environment variables (create this)
```

## 🛠️ Installation

1. **Clone the repository** (if applicable) or navigate to the project directory

2. **Create a virtual environment**:
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Run Django migrations** (if needed):
```bash
python manage.py migrate
```

4. **Create `.env` file** in the root directory:
```env
# Groq AI Configuration
GROQ_API_KEY=your_groq_api_key_here

# Gallabox Configuration
GALLABOX_API_KEY=your_gallabox_api_key
GALLABOX_API_SECRET=your_gallabox_api_secret
GALLABOX_WORKSPACE_ID=your_workspace_id

# Webhook Configuration
WEBHOOK_URL=http://your-domain.com/webhook
PORT=5000

# Optional Configuration
USE_PERSISTENT_MEMORY=true
MAX_HISTORY_PER_USER=10
DEBUG=false
```

## 🚀 Usage

### Start the Webhook Server

```bash
python run.py
# or
python manage.py runserver 0.0.0.0:5000
```

The server will start on port 5000 (or the port specified in `.env`).

### Create a Webhook

```bash
python scripts/create_webhook.py
```

This will create a webhook in Gallabox that forwards incoming messages to your server.

### Send a Test Message

```bash
python scripts/send_test_message.py
```

## 📊 API Endpoints

### `POST /webhook`
Receives incoming WhatsApp messages from Gallabox and responds automatically.
- **CSRF Exempt**: This endpoint is exempt from CSRF protection for webhook compatibility

### `GET /health`
Health check endpoint.

### `GET /stats`
Get conversation statistics (total users, total messages).

### `GET /admin/`
Django admin interface (optional, for database management)

## 💾 Conversation Memory

The bot uses SQLite to store conversation history per user. This allows:
- **Persistent conversations** across server restarts
- **Per-user context** - each user has their own conversation history
- **Scalable storage** - SQLite handles thousands of conversations efficiently

The database is automatically created at `storage/conversations.db` on first use.

## 🧠 AI Capabilities

The bot is trained to:
- **Convert leads** to bookings, pre-bookings, or site visits
- **Recommend properties** based on location, budget, and preferences
- **Handle objections** (price, distance, etc.)
- **Create ethical FOMO** using real availability data
- **Enforce policies** (no couples, no kids, etc.)
- **Escalate to humans** when needed

## 🔧 Configuration

All configuration is managed through environment variables in `.env`:

- `GROQ_API_KEY`: Your Groq API key
- `GALLABOX_API_KEY`: Gallabox API key
- `GALLABOX_API_SECRET`: Gallabox API secret
- `GALLABOX_WORKSPACE_ID`: Gallabox workspace ID
- `WEBHOOK_URL`: Your webhook URL (where Gallabox sends messages)
- `PORT`: Server port (default: 5000)
- `USE_PERSISTENT_MEMORY`: Enable/disable persistent memory (default: true)
- `MAX_HISTORY_PER_USER`: Max conversation history per user (default: 10)

## 📝 Development

### Running in Development Mode

```bash
export DEBUG=true
python src/app.py
```

### Testing the Chatbot

```python
from src.core import WhatsAppChatbot

bot = WhatsAppChatbot()
response = bot.process_incoming_message("917401268091", "Hello")
print(response)
```

## 🐛 Troubleshooting

### Messages Not Being Received

1. Check that the webhook is properly configured in Gallabox
2. Verify your webhook URL is accessible from the internet
3. Check server logs for errors

### Memory Issues

1. Ensure `storage/` directory exists and is writable
2. Check SQLite database permissions
3. Verify `USE_PERSISTENT_MEMORY` is set correctly

### API Errors

1. Verify all API keys are correct in `.env`
2. Check API rate limits
3. Review error messages in server logs

## 📄 License

This project is proprietary software for Truliv.

## 🤝 Support

For issues or questions, contact the development team.

