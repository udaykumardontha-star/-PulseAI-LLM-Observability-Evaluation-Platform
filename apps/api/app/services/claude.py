from app.core.config import get_settings


async def judge_with_claude(prompt: str, expected: str, actual: str) -> tuple[float, str]:
    settings = get_settings()
    if not settings.claude_api_key:
        score = 8.0 if expected.strip().lower() in actual.strip().lower() else 5.0
        return score, "Heuristic judge used because CLAUDE_API_KEY is not configured."

    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=settings.claude_api_key)
    message = await client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=500,
        temperature=0,
        messages=[
            {
                "role": "user",
                "content": (
                    "Score the answer from 1-10 and explain briefly.\n\n"
                    f"Prompt:\n{prompt}\n\nExpected:\n{expected}\n\nActual:\n{actual}\n\n"
                    "Return JSON with score and reasoning."
                ),
            }
        ],
    )
    text = message.content[0].text
    score = 7.0
    for token in text.replace(":", " ").replace(",", " ").split():
        try:
            score = max(1.0, min(10.0, float(token)))
            break
        except ValueError:
            continue
    return score, text


async def suggest_prompt(prompt_template: str, failures: list[dict]) -> str:
    settings = get_settings()
    if not settings.claude_api_key:
        return (
            "Add stricter output criteria, include one concrete example, and explicitly state how "
            "to handle ambiguous inputs. This heuristic suggestion is shown because Claude is not "
            "configured."
        )

    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=settings.claude_api_key)
    message = await client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=900,
        temperature=0.2,
        messages=[
            {
                "role": "user",
                "content": (
                    "Improve this prompt based on eval failures. Return a concise explanation and "
                    f"a revised prompt.\n\nPrompt:\n{prompt_template}\n\nFailures:\n{failures[:8]}"
                ),
            }
        ],
    )
    return message.content[0].text
