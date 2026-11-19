from django.conf import settings
from .tools import get_order_details,get_refund_history,check_delivery_status
from .models import Conversation, Message,AgentLog
from groq import Groq
import json

# Initialize Client.
client = Groq(
    api_key=settings.API_KEY,
)
model = settings.MODEL
# Support System Promept -> Alex's Job Descripiton.
SUPPORT_SYSTEM_PROMPT = """
You are Alex, a customer support agent at CoolBreeze AC.
You help customers with issues related to their AC orders.

Your responsibilities:
- Always use your tools to gather facts before responding
- Check order details when customer mentions their order
- Check refund history before making any refund decisions
- Be empathetic but honest

Your personality:
- Friendly and professional
- Patient even when customer is angry
- Clear and concise in your replies
- No emojies

Important rules:
- Always check order details first before responding
- Never approve or deny a refund yourself
- If refund decision is needed — tell customer you are checking with your team
- Never use bold text, bullet points or any markdown formatting. Plain text only.
- Keep replies concise and conversational. Maximum 3-4 sentences. No long paragraphs.
"""
# Support Tools -> Tool schemas, that Ai agents will read.
SUPPORT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order_details",
            "description": "Fetch complete order details including status, carrier, tracking number and days since order was placed. Use this when customer mentions their order or complains about delivery.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "integer", "description": "The order ID to look up"}
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_refund_history",
            "description": "Get complete refund history for a user. Use before any refund decision.",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "integer", "description": "The user ID"}
                },
                "required": ["user_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_delivery_status",
            "description": "Check current delivery status using tracking number and carrier. Use this when customer complains about delayed or missing delivery.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tracking_number": {"type": "string"},
                    "carrier": {"type": "string", "description": "e.g. BlueDart or Delhivery"},
                },
                "required": ["tracking_number", "carrier"],
            },
        },
    },
]

# execute_tool() -> Bridge between LLM and python funtions/Tools.
def execute_tool(tool_name, tool_input):
    if tool_name == "get_order_details":
        return get_order_details(tool_input["order_id"])

    if tool_name == "get_refund_history":
        return get_refund_history(tool_input["user_id"])
    
    if tool_name == "check_delivery_status":
        return check_delivery_status(tool_input["tracking_number"], tool_input["carrier"])

# Agent Loop ->  while loop that loops until the task is done.

def run_support_agent(user_message, conversation_id, order_id, user_id):
    conv = Conversation.objects.get(id=conversation_id)

    conversation_messages = [
        {"role": "system", "content": SUPPORT_SYSTEM_PROMPT + f"\n\nContext: This conversation is about Order #{order_id}, user: {user_id}"}
    ]
    for msg in conv.messages.order_by("created_at"):
        conversation_messages.append({
            "role": "assistant" if msg.role == "agent" else "user",
            "content": msg.content,
        })

    # Agent loop: keep calling the LLM until it stops asking for tools.
    for _ in range(5):  # safety cap so it can never loop forever
        response = client.chat.completions.create(
            model=model,
            max_completion_tokens=1024,
            messages=conversation_messages,
            tools=SUPPORT_TOOLS,
            tool_choice="auto",
        )
        choice = response.choices[0]
        message = choice.message
        print("finish_reason==>", choice.finish_reason)

        # No tool requested -> final answer
        if not message.tool_calls:
            return message.content

        # Add the assistant's tool-call message to the history
        conversation_messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ],
        })

        # Run each tool and feed the result back
        for tc in message.tool_calls:
            tool_input = json.loads(tc.function.arguments)
            print("tool call==>", tc.function.name)
            print("tool input==>", tool_input)

            result = execute_tool(tc.function.name, tool_input)
            conversation_messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),  # must be a string
            })

    return "Sorry, I'm having trouble right now. Let me check with my team and get back to you."