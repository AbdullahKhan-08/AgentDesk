from groq import Groq

client = Groq(
    api_key = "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"
)
while True:
    user_input = input('You: ')
    completion = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
        {
            "role": "user",
            "content": user_input,
        }
        ],
        temperature=1,
        max_completion_tokens=2048,
        top_p=1,
        reasoning_effort="medium",
        stream=True,
        stop=None
    )
    
    for chunk in completion:
        print(chunk.choices[0].delta.content or "", end="")
    print('\n')    