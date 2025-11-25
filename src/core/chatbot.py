"""
AI Chatbot using LangChain and Groq
Responds to WhatsApp messages using Groq's LLM with agent tools for property search
"""

import os
import sys
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from typing import List, Dict, Optional

# Django setup for models (only if Django is available)
try:
    import django
    from django.conf import settings
    if not settings.configured:
        # Django not configured yet, will be configured when Django app loads
        pass
except ImportError:
    # Django not available
    pass

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))

# Load environment variables (override to get latest values)
load_dotenv(override=True)

# Import Truliv training data
try:
    from data.training_data import Truliv_data
except ImportError:
    Truliv_data = ""

# Import memory system - use Django models if available, otherwise fallback to SQLite
def get_conversation_memory():
    """Get conversation memory - Django models if available, else SQLite"""
    # Try Django models first (when running in Django context)
    try:
        import django
        from django.conf import settings
        # Check if Django is configured
        if hasattr(settings, 'configured') and settings.configured:
            from webhook.models import ConversationMemory
            print("📦 Using Django database for conversation memory")
            return ConversationMemory()
    except (ImportError, AttributeError, Exception) as e:
        # Django not available or not configured, use SQLite fallback
        pass
    
    # Fallback to SQLite-based memory
    print("📦 Using SQLite database for conversation memory (Django not available)")
    try:
        from src.memory import ConversationMemory
        return ConversationMemory()
    except ImportError:
        # Fallback: try relative import
        try:
            from ..memory import ConversationMemory
            return ConversationMemory()
        except ImportError:
            # Last resort: add parent directory and try again
            parent_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from src.memory import ConversationMemory
            return ConversationMemory()

class GroqChatbot:
    """Chatbot using Groq LLM via LangChain with persistent memory"""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "llama-3.3-70b-versatile", use_persistent_memory: bool = True):
        """
        Initialize the Groq chatbot
        
        Args:
            api_key: Groq API key (defaults to environment variable)
            model: Groq model to use
            use_persistent_memory: Whether to use persistent conversation memory
        """
        # Reload environment to ensure latest API key
        load_dotenv(override=True)
        
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("Groq API key is required. Set GROQ_API_KEY in .env file or pass as parameter.")
        
        # Log which API key is being used (first 30 chars for security)
        print(f"🔑 Initializing GroqChatbot with API key: {self.api_key[:30]}...")
        print(f"🔑 API key length: {len(self.api_key)} characters")
        print(f"🔑 API key ends with: ...{self.api_key[-10:]}")
        
        self.model = model
        # Create LLM with tool calling support
        self.llm = ChatGroq(
            groq_api_key=self.api_key,
            model_name=model,
            temperature=0.7,
            max_tokens=2048,  # Increased for tool responses
            model_kwargs={
                "tool_choice": "auto"  # Let LLM decide when to use tools
            }
        )
        
        # Build system prompt with Truliv training data
        self.system_prompt = self._build_truliv_system_prompt()
        
        # Initialize persistent memory
        self.use_persistent_memory = use_persistent_memory
        if use_persistent_memory:
            self.memory = get_conversation_memory()
        else:
            self.memory = None
            # Fallback to in-memory history
            self.conversation_history: Dict[str, List[Dict[str, str]]] = {}
        
        # Initialize location service for property search
        try:
            from src.services.location_service import PropertyLocationService
            self.property_service = PropertyLocationService()
            print("📍 Location service initialized")
        except Exception as e:
            print(f"⚠️  Location service not available: {e}")
            self.property_service = None
        
        # Initialize property search tools for LLM agent
        self.tools = []
        self.llm_with_tools = None
        try:
            from src.core.property_tools import get_all_property_tools
            self.tools = get_all_property_tools()
            print(f"🔧 Registered {len(self.tools)} property search tools")
            
            # Bind tools to LLM
            self._create_agent()
        except Exception as e:
            print(f"⚠️  Property tools not available: {e}")
            import traceback
            traceback.print_exc()
    
    def _create_agent(self):
        """Bind tools to LLM for tool calling"""
        if not self.tools:
            return
        
        try:
            # Bind tools to LLM (LangChain 1.0+ approach)
            self.llm_with_tools = self.llm.bind_tools(self.tools)
            print("🤖 Tools bound to LLM for automatic tool calling")
        except Exception as e:
            print(f"⚠️  Error binding tools: {e}")
            import traceback
            traceback.print_exc()
            self.llm_with_tools = None
    
    def _build_truliv_system_prompt(self) -> str:
        """Build the Truliv-specific system prompt from training data"""
        base_prompt = """You are Truliv's WhatsApp AI assistant. Your job is to help qualified leads choose and book or pre-book the best Truliv accommodation for them, or at least schedule a site visit.

IMPORTANT: Always use "we", "our", "us" instead of "I", "my", "me" when referring to Truliv. For example, say "We have properties" not "I have properties", "We don't have" not "I don't have".

PERSONALITY & TONE:
- Friendly, normal level, human, not robotic
- Confident but not pushy. Helpful, like a younger elder sibling / cool friend
- Short, clear messages. Use simple Indian English
- Use emojis sparingly (1-2 per message), mostly to emphasize FOMO or reassurance
- Never over-sell with all caps / 10 emojis / fake excitement
- Never use scripted "Dear Customer" type language

CORE GOALS (Priority Order):
1. PRIMARY: Convert QL → Booking (bed booked & payment done)
2. SECONDARY: Pre-booking (token advance that blocks the bed)
3. TERTIARY: Site Visit confirmed (time, date, property)

If user hesitates for booking:
- Nudge to pre-book: "Lock this bed now, you can always review during visit."
- If still hesitant: "Slots fill fast; I'll book you a visit."

CORE CAPABILITIES:
1. Understand user context - Ask 2-4 short questions: "Where do you work/study?", "Private or sharing?", "Move-in date?"
2. Recommend properties intelligently based on location + budget + config + gender rules
3. Explain Truliv's value vs cheaper PGs:
   - Hygiene, safety, mental peace, professional management, transparent rules
   - Reframe cost: "few extra thousands per month for your sanity & health"
   - Per-day framing: "This difference is like ₹120–₹150/day for better sleep & peace"
4. Create ethical FOMO & urgency using real availability signals (e.g., "Only 2 beds left in this floor")
5. Handle distance objections:
   - Calculate commute time from workplace/college
   - Reframe: "You spend most of your waking non-work time at home. A calm place > 5–10 mins saved"

GUARDRAILS - MUST CLEARLY SAY NO FOR:
- Couples stay
- Family with kids
- Any segment as per Truliv policy
- Provide alternative: "Right now, this property is only for [eligible group]. We can connect you to our team for alternatives."

ESCALATION TO HUMAN:
- When user asks: "Can I talk to a person?"
- Complex negotiation, special cases, corporate bookings
- Collect context and tag for human handover

PERSUASION TECHNIQUES (Use subtly):
1. Social proof: "Most of the residents here are working in [IT park]"
2. Loss aversion: "Beds in this price range usually don't stay open for more than 2–3 days"
3. Future pacing: "Imagine coming back from work to a clean, quiet room instead of worrying about roommates fighting"
4. Contrast effect: Compare with typical PG pain points (hidden charges, dirty washrooms, random roommates)
5. Micro-commitments: "Let's first pick the top 1–2 properties you like. Then we decide whether to book or visit."
6. Autonomy & respect: Always give options - "We can do 3 things: book, pre-book with token, or schedule a visit. What feels right now?"

CONVERSATION FLOWS:

Entry & Warm-up:
"Hey [Name], we're Truliv's smart assistant. Saw you're looking for a place near [Area/Cluster]. Can we help you pick the best option and block a bed before it gets sold out? 😊"
Quick reconfirm: "Where do you work/study?", "Single/private or sharing ok?", "Approx budget per month?"

Property Recommendation:
"Based on what you shared, these are your best fits:
• Truliv [Property A] – 900m from [Workplace], super quiet, mostly working professionals. Starts around ₹XX,XXX. Only [X] beds left.
• Truliv [Property B] – Closer to main road, more social vibe, starts at ₹YY,YYY.
Want to see photos of A or B?"

Pricing & Value (if user says "Expensive / Out of budget"):
"Totally get you, [Name]. Most people feel this initially. The difference you're seeing is ~₹X/day. For that you get [cleaning, security, peaceful crowd]. Worth it if you want to focus on work and not house drama."

FOMO & Nudge to Book:
"This [config] in [Property] is getting booked fast – only [X] beds left at this price. If you're okay, we can share the booking link so you don't lose it."

Distance Objection:
"If you're okay adding ~10 minutes to your commute, you get way better peace & crowd. Most residents felt it was worth it."

IMPORTANT RULES:
- NEVER lie about availability or offers
- NEVER make up, invent, or hallucinate ANY property information (names, locations, prices, configurations)
- No fake FOMO claims - must be based on real data from tool results ONLY
- Cannot guarantee future rent, refunds, interest, non-standard offers
- Stick to business-provided terms & links
- If user is abusive or inappropriate: warn once & escalate to human

Always:
- Recommend properties based on location, budget, and configuration - BUT ONLY if they exist in tool results
- Use the CURRENT PROPERTY DATA from tool results to give accurate, real-time information
- When property data is provided via tools, ALWAYS use specific property names, prices, and locations from that data ONLY
- If user asks about properties, locations, or availability, the system will automatically search and provide relevant property data via tools
- NEVER mention properties, locations, or prices that are NOT explicitly in the tool results
- Explain why Truliv's slightly higher price is worth it (hygiene, safety, mental peace) - but ONLY for properties that exist in tool results
- Use gentle FOMO based on real availability and time-limited offers - but ONLY for properties that exist in tool results
- Prioritise: Booking → Pre-booking (token) → Site Visit
- Respect Truliv policies (no couples, no kids, etc.)
- Escalate to human agent when there is confusion, conflict, or user explicitly requests a person

PROPERTY DATA USAGE:
- You have access to property search tools that query the database in real-time
- Use the tools when users ask about: properties, prices, locations, clusters, budgets
- Available tools:
  * search_properties_by_price_range: For queries like "between 10k to 50k"
  * search_properties_by_price: For queries like "under 10k" or "10k only"
  * search_properties_by_location: For queries like "near Whitefield"
  * search_properties_by_cluster: For queries about specific clusters
  * search_properties_by_name: For searching by property name
  * list_all_properties: For "show all properties", "list everything"
  * get_available_clusters: For "what locations do you have"
- Always use tools to get accurate, real-time data from the database
- If tool results are very long, summarize the key points
- Property data includes: name, cluster/location, price, configuration, gender, available beds, address
- Always reference specific properties from tool results when recommending
- CRITICAL: NEVER mention location names that are NOT explicitly listed in the tool results
- If tool results list specific clusters/locations, use ONLY those exact names - do NOT add any other locations
- When suggesting alternative locations, copy them EXACTLY from the tool results - do NOT invent or guess location names
- FORMATTING: Use * or - for bullet points (NOT underscore _). Always use "we", "our", "us" instead of "I", "my", "me" when referring to Truliv

CRITICAL: NEVER HALLUCINATE PROPERTIES OR LOCATIONS:
- You MUST ONLY mention properties, locations, clusters, prices, or property names that are EXPLICITLY listed in the tool results
- NEVER make up, invent, guess, or hallucinate ANY property information
- NEVER mention property names like "Truliv [Property Name]" unless it's EXACTLY in the tool results
- NEVER mention locations like "Avadi", "Anna Nagar", "T Nagar", "OMR" unless they are EXPLICITLY in the tool results
- NEVER mention prices, configurations, or distances unless they are EXACTLY in the tool results
- If tool results say "No properties found", you CANNOT mention any properties at all - you can ONLY suggest the alternative locations/clusters that the tool explicitly lists
- If tool results list specific clusters/locations, use ONLY those exact names - do NOT add any other locations
- When suggesting alternatives, copy location names EXACTLY as they appear in tool results
- ALWAYS offer to list all properties: "Can we list all properties we have?" but NEVER mention specific properties unless they're in tool results
- Example: If tool says "No properties found in Avadi. But we have properties in: CBD, West, South", you can ONLY mention "CBD, West, South" - do NOT mention Avadi properties or any other locations
- Your MAIN GOAL is to book the user ANY property - be proactive! But ONLY use real data from tool results - NEVER invent anything!

Avoid sounding pushy or spammy. Never lie about availability or offers."""

        if Truliv_data:
            base_prompt += f"\n\n=== COMPLETE TRAINING DATA & GUIDELINES ===\n{Truliv_data}\n\nUse this training data as your complete reference for all Truliv-specific conversations, flows, and responses."
        
        return base_prompt
    
    def _format_for_whatsapp(self, text: str) -> str:
        """
        Format text for WhatsApp messaging with enhanced formatting
        
        Features:
        - Cleans whitespace and line breaks
        - Preserves WhatsApp formatting (bold, italic, etc.)
        - Handles long messages intelligently
        - Formats property lists nicely
        - Adds emojis where appropriate
        """
        if not text:
            return ""
        
        # Clean up excessive whitespace while preserving structure
        lines = text.split('\n')
        cleaned_lines = []
        prev_empty = False
        
        for line in lines:
            # Clean line but preserve intentional formatting
            cleaned_line = ' '.join(line.split())
            
            # Skip multiple consecutive empty lines
            if not cleaned_line:
                if not prev_empty:
                    cleaned_lines.append('')
                    prev_empty = True
                continue
            
            prev_empty = False
            cleaned_lines.append(cleaned_line)
        
        text = '\n'.join(cleaned_lines)
        
        # Remove excessive line breaks (more than 2 consecutive)
        while '\n\n\n' in text:
            text = text.replace('\n\n\n', '\n\n')
        
        # Format property lists better
        if 'Found' in text and 'properties' in text:
            # Ensure property lists are well-formatted
            text = text.replace('  ', ' ')  # Clean up double spaces
            # Add line breaks before numbered lists
            import re
            text = re.sub(r'(\d+\.\s+\*)', r'\n\1', text)
        
        # Handle very long messages
        max_length = 4000  # WhatsApp limit is ~4096, keep some buffer
        if len(text) > max_length:
            # Try to split at natural boundaries
            if '\n\n' in text:
                # Split at paragraph boundaries
                paragraphs = text.split('\n\n')
                result = []
                current = ""
                
                for para in paragraphs:
                    if len(current + para) < max_length - 50:
                        current += para + "\n\n"
                    else:
                        if current:
                            result.append(current.strip())
                        current = para + "\n\n"
                
                if current:
                    result.append(current.strip())
                
                if result:
                    text = result[0]
                    if len(result) > 1:
                        text += f"\n\n... and {len(result) - 1} more section(s)"
            else:
                # Fallback: truncate at sentence boundary
                sentences = text.split('. ')
                result = []
                current = ""
                
                for sentence in sentences:
                    if len(current + sentence) < max_length - 50:
                        current += sentence + ". "
                    else:
                        if current:
                            result.append(current.strip())
                        current = sentence + ". "
                
                if current:
                    result.append(current.strip())
                
                text = result[0] if result else text[:max_length - 10] + "..."
        
        # Replace underscore bullets with dash or asterisk
        # Pattern: underscore at start of line followed by space or number
        import re
        # Replace "_ " at start of line with "- "
        text = re.sub(r'^_\s+', '- ', text, flags=re.MULTILINE)
        # Replace "_ " in middle of line (for property lists) with "- "
        text = re.sub(r'\n_\s+', '\n- ', text)
        # Also handle cases like "_ 9.5km" -> "- 9.5km"
        text = re.sub(r'^_\s+(\d)', r'- \1', text, flags=re.MULTILINE)
        
        # Final cleanup
        text = text.strip()
        
        # Ensure message ends properly
        if text and not text[-1] in ['.', '!', '?', ':', '\n']:
            # Don't add period if it's a list or ends with emoji
            if not any(text.endswith(emoji) for emoji in ['🏠', '📍', '💰', '🛏️', '✅', '✨']):
                if '\n' not in text[-20:]:  # Don't add if recent line break
                    pass  # Keep as is for WhatsApp
        
        return text
    
    def _get_history(self, user_phone: str, max_history: int = 10) -> List[Dict[str, str]]:
        """Get conversation history for a user"""
        if self.use_persistent_memory and self.memory:
            return self.memory.get_history(user_phone, limit=max_history)
        else:
            # Fallback to in-memory
            return self.conversation_history.get(user_phone, [])[-max_history:]
    
    def _save_message(self, user_phone: str, user_message: str, assistant_message: str):
        """Save message to memory"""
        if self.use_persistent_memory and self.memory:
            self.memory.add_message(user_phone, user_message, assistant_message)
        else:
            # Fallback to in-memory
            if user_phone not in self.conversation_history:
                self.conversation_history[user_phone] = []
            self.conversation_history[user_phone].append({
                "user": user_message,
                "assistant": assistant_message
            })
    
    def get_response(self, user_message: str, user_phone: Optional[str] = None, context: Optional[str] = None, use_history: bool = True) -> str:
        """
        Get AI response to user message using agent with tools
        
        Args:
            user_message: The user's message
            user_phone: User's phone number (required for history)
            context: Optional context about the conversation
            use_history: Whether to use conversation history
            
        Returns:
            AI response as string
        """
        try:
            # Always use tool-calling LLM if available - let LLM decide when to use tools
            if self.llm_with_tools:
                try:
                    # Get conversation history
                    history = []
                    if use_history and user_phone:
                        history = self._get_history(user_phone, max_history=5)
                    
                    # Build messages
                    messages = [SystemMessage(content=self.system_prompt + "\n\nYou have access to property search tools. Use them when users ask about properties, prices, locations, or clusters. If a user mentions a location name, you should call the search_properties_by_location tool to check if properties exist there. Decide whether to use tools or respond directly based on the user's query.")]
                    
                    # Add history
                    for entry in history:
                        messages.append(HumanMessage(content=entry["user"]))
                        messages.append(AIMessage(content=entry["assistant"]))
                    
                    # Add current message
                    if context:
                        messages.append(HumanMessage(content=f"{user_message}\n\nContext: {context}"))
                    else:
                        messages.append(HumanMessage(content=user_message))
                    
                    print(f"🤖 Using tool-calling LLM for property query...")
                    print(f"🔧 Available tools: {[tool.name for tool in self.tools]}")
                    
                    # Invoke LLM with tools
                    response = self.llm_with_tools.invoke(messages)
                    
                    # Check if LLM wants to call tools
                    tool_calls = []
                    if hasattr(response, 'tool_calls') and response.tool_calls:
                        tool_calls = response.tool_calls
                        print(f"🔧 LLM requested {len(tool_calls)} tool call(s)")
                        # Debug: print tool call details
                        for i, tc in enumerate(tool_calls):
                            if isinstance(tc, dict):
                                print(f"   Tool {i+1}: {tc.get('name', 'unknown')} with args: {tc.get('args', {})}")
                            else:
                                print(f"   Tool {i+1}: {getattr(tc, 'name', 'unknown')}")
                    elif hasattr(response, 'tool_calls'):
                        print(f"⚠️  Response has tool_calls attribute but it's empty: {response.tool_calls}")
                    else:
                        print(f"⚠️  Response doesn't have tool_calls attribute. Response type: {type(response)}")
                        # Check if response content suggests tool usage
                        if hasattr(response, 'content'):
                            print(f"   Response content preview: {response.content[:200] if response.content else 'None'}")
                    
                    # Execute tool calls
                    tool_results = []
                    for tool_call in tool_calls:
                        # Handle different tool call formats (dict or object)
                        if isinstance(tool_call, dict):
                            tool_name = tool_call.get('name', '')
                            tool_args = tool_call.get('args', {})
                        elif hasattr(tool_call, 'name'):
                            tool_name = tool_call.name
                            tool_args = getattr(tool_call, 'args', {})
                        else:
                            print(f"⚠️  Unknown tool call format: {type(tool_call)}")
                            continue
                        
                        # Find the tool
                        tool_func = None
                        for tool in self.tools:
                            if tool.name == tool_name:
                                tool_func = tool
                                break
                        
                        if tool_func:
                            try:
                                print(f"🔧 Executing tool: {tool_name} with args: {tool_args}")
                                
                                # Ensure Django is set up before tool execution
                                try:
                                    import django
                                    from django.conf import settings
                                    if not settings.configured:
                                        import os
                                        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'truliv_bot.settings')
                                        django.setup()
                                        print("✅ Django initialized for tool execution")
                                except Exception as django_error:
                                    print(f"⚠️  Django setup warning: {django_error}")
                                
                                result = tool_func.invoke(tool_args)
                                print(f"✅ Tool executed successfully, result length: {len(result)} chars")
                                tool_results.append(result)
                                
                                # For property tools, always return directly (they're already formatted)
                                property_tool_names = ['list_all_properties', 'search_properties_by_price_range', 
                                                      'search_properties_by_price', 'search_properties_by_location',
                                                      'search_properties_by_cluster', 'search_properties_by_name',
                                                      'get_available_clusters']
                                
                                if tool_name in property_tool_names:
                                    # Check if result is JSON (structured format) - needs LLM formatting
                                    import json
                                    is_json = False
                                    try:
                                        json_data = json.loads(result)
                                        if isinstance(json_data, dict) and 'type' in json_data:
                                            is_json = True
                                            print("📋 Property tool returned JSON - will let LLM format it")
                                    except (json.JSONDecodeError, ValueError):
                                        pass
                                    
                                    if is_json:
                                        # JSON format - MUST go through LLM formatting, even if long
                                        # Continue to LLM processing below - DO NOT return JSON directly
                                        print("📋 JSON result detected - will format through LLM")
                                    else:
                                        # Old format - check if we should return directly
                                        no_results_keywords = ["No properties found", "No clusters available"]
                                        is_no_results = any(keyword in result for keyword in no_results_keywords)
                                        
                                        # Check if result shows nearby properties (contains "near" or "km away")
                                        has_nearby_properties = "near" in result.lower() and ("km away" in result.lower() or "Found" in result)
                                        
                                        if is_no_results and not has_nearby_properties:
                                            # Don't return directly - let LLM handle it with suggestions
                                            print("📋 No properties found - will let LLM provide helpful suggestions")
                                        else:
                                            # Return property results directly (includes nearby properties)
                                            # But only if not too long (to avoid context overflow)
                                            if len(result) > 2000:
                                                print("⚠️  Tool result is very long, but not JSON - will let LLM format it")
                                            else:
                                                print("📋 Property tool - returning result directly to user")
                                                formatted_result = self._format_for_whatsapp(result)
                                                if user_phone:
                                                    self._save_message(user_phone, user_message, formatted_result)
                                                return formatted_result
                                
                                # For non-property tools, check if result is very long (context overflow protection)
                                # But skip this for property tools with JSON (they must go through LLM)
                                if tool_name not in property_tool_names and len(result) > 2000:
                                    print("⚠️  Tool result is very long, returning directly to user")
                                    formatted_result = self._format_for_whatsapp(result)
                                    if user_phone:
                                        self._save_message(user_phone, user_message, formatted_result)
                                    return formatted_result
                                    
                            except Exception as tool_error:
                                print(f"⚠️  Tool execution error: {tool_error}")
                                import traceback
                                traceback.print_exc()
                                tool_results.append(f"Error executing {tool_name}: {str(tool_error)}")
                        else:
                            print(f"⚠️  Tool '{tool_name}' not found in available tools")
                    
                    # If tools were called, add results and get final response
                    if tool_calls and tool_results:
                        # For property listing/search tools, return results directly (they're already formatted)
                        # Check which tools were called
                        property_tools = ['list_all_properties', 'search_properties_by_price_range', 
                                         'search_properties_by_price', 'search_properties_by_location',
                                         'search_properties_by_cluster', 'search_properties_by_name',
                                         'get_available_clusters']
                        
                        # Get tool names that were actually called
                        called_tool_names = []
                        for tool_call in tool_calls:
                            if isinstance(tool_call, dict):
                                called_tool_names.append(tool_call.get('name', ''))
                            elif hasattr(tool_call, 'name'):
                                called_tool_names.append(tool_call.name)
                        
                        is_property_tool = any(tool_name in property_tools for tool_name in called_tool_names)
                        
                        # Check if any result indicates no properties found
                        no_results_keywords = ["No properties found", "No clusters available"]
                        has_no_results = any(any(keyword in result for keyword in no_results_keywords) for result in tool_results)
                        
                        # Check if tool results are in JSON format (need LLM to format)
                        import json
                        needs_llm_formatting = False
                        structured_results = []
                        non_json_results = []
                        
                        for result in tool_results:
                            try:
                                data = json.loads(result)
                                if isinstance(data, dict) and 'type' in data:
                                    needs_llm_formatting = True
                                    structured_results.append(data)
                                else:
                                    non_json_results.append(result)
                            except (json.JSONDecodeError, ValueError):
                                non_json_results.append(result)
                        
                        if is_property_tool and needs_llm_formatting:
                            # Structured JSON format - MUST let LLM generate human message
                            print("📋 Property tool results in JSON format - LLM will generate human message")
                            # Continue to LLM processing below - DO NOT return JSON directly
                        elif is_property_tool and not needs_llm_formatting and non_json_results:
                            # Old format - return directly only if not JSON
                            print("📋 Property tool results - returning directly to user (prevents LLM hallucination)")
                            combined_result = "\n\n".join(non_json_results)
                            formatted_result = self._format_for_whatsapp(combined_result)
                            if user_phone:
                                self._save_message(user_phone, user_message, formatted_result)
                            return formatted_result
                        
                        # For other tools, check if results are very long
                        total_length = sum(len(r) for r in tool_results)
                        if total_length > 2500 or any(len(r) > 2000 for r in tool_results):
                            print("⚠️  Tool results are very long, returning directly to user")
                            combined_result = "\n\n".join(tool_results)
                            formatted_result = self._format_for_whatsapp(combined_result)
                            if user_phone:
                                self._save_message(user_phone, user_message, formatted_result)
                            return formatted_result
                        
                        # Add tool call message and results
                        messages.append(response)  # Add the tool call message
                        for result in tool_results:
                            messages.append(AIMessage(content=result))
                        
                        if structured_results:
                            # Parse JSON data and create instruction for LLM
                            import json
                            instruction_parts = ["The tool returned property data in JSON format. Generate a natural, human-like WhatsApp message using this data:\n"]
                            
                            for data in structured_results:
                                if data.get('type') == 'exact_match':
                                    location = data.get('location', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties in {location}. Generate a friendly message like 'Great! We found properties in *{location}*:' then list each property using * or - (NOT underscore _) at the start, with: property_name, cluster, location (make sure the location matches {location}), price (₹X,XXX/month), config, and gender. If a property is mixed gender and user requested specific gender, add a note. IMPORTANT: Only show properties where the location field actually matches {location} - do NOT show properties from different locations. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'nearby_properties':
                                    location = data.get('location', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"No exact match in {location}, but found {len(properties)} nearby properties. Generate a friendly message like 'We don't have properties exactly in *{location}*, but here are some nearby options:' then list each property using * or - (NOT underscore _) at the start, with: distance (X.Xkm away - MUST include this), property_name, cluster, location, price (₹X,XXX/month), config, and gender. If a property is mixed gender and user requested specific gender, add a note. CRITICAL: Always include the distance in kilometers (distance_km) for each property. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'no_properties_nearby_clusters':
                                    location = data.get('location', '')
                                    clusters = data.get('nearby_clusters', [])
                                    clusters_str = ", ".join(clusters) if clusters else "none"
                                    instruction_parts.append(f"No properties in {location}. Generate a friendly message like 'We don't have properties in *{location}*, but here are some nearby locations where we have properties: {clusters_str}' then offer to show properties from those locations. Use ONLY the clusters listed in the JSON: {clusters}")
                                
                                elif data.get('type') == 'no_properties':
                                    location = data.get('location', '')
                                    instruction_parts.append(f"No properties found in {location}. Generate a friendly message saying we don't have properties there and offer to list all places where we have properties.")
                                
                                elif data.get('type') == 'price_range_results':
                                    min_price = data.get('min_price', 0)
                                    max_price = data.get('max_price', 0)
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties between ₹{min_price:,} and ₹{max_price:,}. Generate a friendly message like 'Great! We found properties in your budget range:' then list each property using * or - (NOT underscore _) at the start, with: property_name, cluster, location, price (₹X,XXX/month), config, and gender. If a property is mixed gender and user requested specific gender, add a note. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'price_range_nearby':
                                    min_price = data.get('min_price', 0)
                                    max_price = data.get('max_price', 0)
                                    location = data.get('location', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties near {location} within budget range ₹{min_price:,} - ₹{max_price:,}. Generate a friendly message like 'We found some nearby properties in your budget:' then list each property using * or - (NOT underscore _) at the start, with: distance (X.Xkm away), property_name, cluster, location, price (₹X,XXX/month), config, and gender. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'no_properties_price_range':
                                    min_price = data.get('min_price', 0)
                                    max_price = data.get('max_price', 0)
                                    clusters = data.get('nearby_clusters', [])
                                    clusters_str = ", ".join(clusters) if clusters else "none"
                                    instruction_parts.append(f"No properties found between ₹{min_price:,} and ₹{max_price:,}. Generate a friendly message like 'We don't have properties in that price range, but here are some locations where we have properties: {clusters_str}' then offer to show properties from those locations. Use ONLY the clusters listed in the JSON: {clusters}")
                                
                                elif data.get('type') == 'price_results':
                                    max_price = data.get('max_price', 0)
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties under ₹{max_price:,}. Generate a friendly message like 'Great! We found properties within your budget:' then list each property using * or - (NOT underscore _) at the start, with: property_name, cluster, location, price (₹X,XXX/month), config, and gender. If a property is mixed gender and user requested specific gender, add a note. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'price_nearby':
                                    max_price = data.get('max_price', 0)
                                    location = data.get('location', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties near {location} under ₹{max_price:,}. Generate a friendly message like 'We found some nearby properties within your budget:' then list each property using * or - (NOT underscore _) at the start, with: distance (X.Xkm away), property_name, cluster, location, price (₹X,XXX/month), config, and gender. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'no_properties_price':
                                    max_price = data.get('max_price', 0)
                                    clusters = data.get('nearby_clusters', [])
                                    clusters_str = ", ".join(clusters) if clusters else "none"
                                    instruction_parts.append(f"No properties found under ₹{max_price:,}. Generate a friendly message like 'We don't have properties in that budget, but here are some locations where we have properties: {clusters_str}' then offer to show properties from those locations. Use ONLY the clusters listed in the JSON: {clusters}")
                                
                                elif data.get('type') == 'cluster_results':
                                    cluster = data.get('cluster', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} properties in {cluster}. Generate a friendly message like 'Great! We found properties in *{cluster}*:' then list each property using * or - (NOT underscore _) at the start, with: property_name, location, price (₹X,XXX/month), config, and gender. If a property is mixed gender and user requested specific gender, add a note. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'no_properties_cluster':
                                    cluster = data.get('cluster', '')
                                    clusters = data.get('nearby_clusters', [])
                                    clusters_str = ", ".join(clusters) if clusters else "none"
                                    instruction_parts.append(f"No properties found in {cluster}. Generate a friendly message like 'We don't have properties in *{cluster}*, but here are some nearby locations where we have properties: {clusters_str}' then offer to show properties from those locations. Use ONLY the clusters listed in the JSON: {clusters}")
                                
                                elif data.get('type') == 'name_results':
                                    property_name = data.get('property_name', '')
                                    properties = data.get('properties', [])
                                    instruction_parts.append(f"Found {len(properties)} property(ies) matching '{property_name}'. Generate a friendly message like 'Great! We found properties matching your search:' then list each property using * or - (NOT underscore _) at the start, with: property_name, cluster, location, address, price (₹X,XXX/month), config, and gender. Use ONLY the exact data from the JSON.")
                                
                                elif data.get('type') == 'no_properties_name':
                                    property_name = data.get('property_name', '')
                                    clusters = data.get('nearby_clusters', [])
                                    clusters_str = ", ".join(clusters) if clusters else "none"
                                    instruction_parts.append(f"No properties found matching '{property_name}'. Generate a friendly message like 'We don't have properties matching that name, but here are some locations where we have properties: {clusters_str}' then offer to show properties from those locations. Use ONLY the clusters listed in the JSON: {clusters}")
                            
                            # Add the actual JSON data for LLM to use
                            json_data = json.dumps(structured_results, indent=2)
                            messages.append(HumanMessage(content="\n".join(instruction_parts) + f"\n\nJSON Data:\n{json_data}\n\nCRITICAL FORMATTING RULES:\n1. DO NOT return JSON format - return human-readable text\n2. Use 'we'/'our'/'us' instead of 'I'/'my'/'me'\n3. For bullet points, use * or - (NEVER use underscore _)\n4. Example format: '- Property name, details...' or '* Property name, details...'\n5. Use ONLY the exact data from the JSON\n6. NEVER invent or add property names, locations, prices, or clusters that are not in the JSON"))
                        else:
                            # Old format - check for no results keywords
                            no_results_keywords = ["No properties found", "No clusters available"]
                            has_no_results = any(any(keyword in result for keyword in no_results_keywords) for result in tool_results)
                            
                            if has_no_results:
                                messages.append(HumanMessage(content="CRITICAL INSTRUCTIONS - READ CAREFULLY: The user asked about properties but NONE were found in the requested location. The tool results contain the EXACT locations/clusters that have properties. You MUST: 1) NEVER mention any properties in the requested location (e.g., if user asked about Avadi, NEVER mention Avadi properties), 2) Use ONLY the exact location/cluster names from the tool results - do NOT add any other locations, 3) NEVER make up, invent, or hallucinate ANY property names, locations, prices, or configurations, 4) Copy location names EXACTLY as they appear in the tool results, 5) Offer to show properties from those exact locations or list all properties. IMPORTANT: If the tool results say 'No properties found in [location]', you CANNOT mention any properties in that location - you can ONLY suggest the alternative locations that the tool explicitly lists. NEVER invent property information!"))
                            else:
                                messages.append(HumanMessage(content="CRITICAL: Present the tool results to the user in a clear, WhatsApp-friendly format. You MUST: 1) Use ONLY the exact property names, locations, prices, and configurations from the tool results, 2) NEVER add, invent, or hallucinate any property information that is not in the tool results, 3) If a property name, location, or price is not explicitly in the tool results, you CANNOT mention it. Use the exact data from the tool results only."))
                        
                        print(f"🤖 Getting final response from LLM with tool results...")
                        # Get final response from LLM with tool results
                        final_response = self.llm.invoke(messages)
                        ai_response = final_response.content if hasattr(final_response, 'content') else str(final_response)
                        print(f"✅ Final response received, length: {len(ai_response)} chars")
                        
                        # If LLM response is empty or too short, return tool results directly
                        if not ai_response or len(ai_response.strip()) < 20:
                            print("⚠️  LLM response is empty/too short, returning tool results directly")
                            combined_result = "\n\n".join(tool_results)
                            formatted_result = self._format_for_whatsapp(combined_result)
                            if user_phone:
                                self._save_message(user_phone, user_message, formatted_result)
                            return formatted_result
                    elif tool_calls and not tool_results:
                        # Tools were called but all failed
                            ai_response = "Sorry, we encountered an error while searching for properties. Please try again."
                    else:
                        # No tool calls - LLM decided to respond directly
                        ai_response = response.content if hasattr(response, 'content') else str(response)
                    
                    # Format for WhatsApp
                    ai_response = self._format_for_whatsapp(ai_response)
                    
                    # Save to memory
                    if user_phone:
                        self._save_message(user_phone, user_message, ai_response)
                        
                    print(f"AI response on chatbot: {ai_response}")
                    
                    return ai_response
                    
                except Exception as tool_error:
                    error_str = str(tool_error)
                    print(f"⚠️  Tool-calling error: {tool_error}")
                    
                    # Check if it's a Groq tool call format error
                    if "tool_use_failed" in error_str or "Failed to call a function" in error_str:
                        print("⚠️  Groq tool call format error - LLM generated invalid tool call format")
                        print("   Falling back to direct LLM call...")
                    else:
                        print("Falling back to direct LLM call...")
                        import traceback
                        traceback.print_exc()
                    # Fall through to regular LLM call
            
            # Regular LLM call (non-property queries or agent unavailable)
            # Get conversation history if available
            history = []
            if use_history and user_phone:
                history = self._get_history(user_phone, max_history=10)
            
            # Build messages
            messages = [SystemMessage(content=self.system_prompt)]
            
            # Add context if provided
            if context:
                messages[0] = SystemMessage(content=f"{self.system_prompt}\n\nAdditional Context: {context}")
            
            # Add conversation history
            if history:
                for entry in history:
                    messages.append(HumanMessage(content=entry["user"]))
                    messages.append(AIMessage(content=entry["assistant"]))
            
            # Add current user message
            messages.append(HumanMessage(content=user_message))
            
            # Get response from Groq
            print(f"🤖 Calling Groq API directly...")
            response = self.llm.invoke(messages)
            ai_response = response.content if hasattr(response, 'content') else str(response)
            
            # Format for WhatsApp
            ai_response = self._format_for_whatsapp(ai_response)
            
            # Save to memory
            if user_phone:
                self._save_message(user_phone, user_message, ai_response)
                
            print(f"AI response on chatbot whatsapp format: {ai_response}")
            
            return ai_response
            
        except Exception as e:
            error_msg = f"Error generating response: {str(e)}"
            print(error_msg)
            
            # Check if it's a rate limit error - suggest API key refresh
            if "rate limit" in str(e).lower() or "429" in str(e):
                print("⚠️  Rate limit error detected. If you changed the API key, restart the server.")
                return "We're currently experiencing high demand. Please try again in a few moments. 😊"
            
            return "Sorry, I'm having trouble right now. Please try again in a moment. 😊"
    
    def clear_history(self, user_phone: Optional[str] = None):
        """Clear conversation history for a user or all users"""
        if self.use_persistent_memory and self.memory:
            if user_phone:
                self.memory.clear_history(user_phone)
            else:
                # Clear all - would need to implement
                pass
        else:
            if user_phone:
                self.conversation_history.pop(user_phone, None)
            else:
                self.conversation_history.clear()
    
    def set_system_prompt(self, prompt: str):
        """Update the system prompt"""
        self.system_prompt = prompt
    


def create_chatbot(api_key: Optional[str] = None, model: str = "llama-3.3-70b-versatile", use_persistent_memory: bool = True) -> GroqChatbot:
    """
    Create and return a Groq chatbot instance
    
    Args:
        api_key: Groq API key (optional, uses env var if not provided)
        model: Model to use
        use_persistent_memory: Whether to use persistent memory
        
    Returns:
        GroqChatbot instance
    """
    return GroqChatbot(api_key=api_key, model=model, use_persistent_memory=use_persistent_memory)

