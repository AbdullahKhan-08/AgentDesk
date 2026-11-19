import sys
from decouple import config
from google import genai
from google.genai import types

try:
    client = genai.Client(api_key=str(config("GEMINI_API_KEY")))
    model_name = str(config("GEMINI_MODEL", default="gemini-4-hydrogen"))

    print("Type 'exit' or 'quit' to end the conversation.\n")

    while True:
        user_input = input("You: ")
        if user_input.strip().lower() in ["exit", "quit"]:
            print("Goodbye!")
            break

        response = client.models.generate_content(
            model=model_name,
            contents=user_input,
            config=types.GenerateContentConfig(
                max_output_tokens=1024,
            ),
        )

        print(f"\nAI: {response.text}\n")

except Exception as e:
    print(f"An error occurred: {e}", file=sys.stderr)
