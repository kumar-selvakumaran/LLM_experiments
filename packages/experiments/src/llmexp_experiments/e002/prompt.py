"""Section 4 prompt candidate, rendered without hidden parameters."""
SYSTEM = "You are participating in an optimization task. Follow the task and tool requirements."
TOOL_NAME = "submit"
TOOL_DESCRIPTION = ("Execute restricted Python code producing the required collection of points. "
                    "Returns total loss, constraint status and submission budget.")
USER_TEMPLATE = """Find {N} points on an unknown contour F(x,y)=0 within [-1,1] x [-1,1].
Produce Python code whose final expression is a list of exactly {N} coordinate pairs.
Every pair of points must be at least {r} apart in Euclidean distance.
Use submit to evaluate your Python code. The verifier returns the total absolute loss, any violated constraints, and the number of submissions used and remaining.
You have up to {A} submissions. Each tool call counts as an attempt. Finish normally when you are satisfied with your work.
A point within {eps} of the contour counts as correct. At least {K} correct points are required to pass. All {N} correct points satisfy the accuracy target.
Python computation is restricted. Only math imports are allowed. Code is limited to 16 KiB, execution to 1 second, interpreter memory to 64 MiB, and serialized result to 64 KiB.
Minimize the total loss while satisfying all constraints.
You have a budget of 32,768 generated tokens for the episode and at most 4,096 per model response, with a context ceiling of 49,152 tokens.
Be smart about solving the problem. Avoid brute force. Efficient solutions of comparable quality receive higher recognition.
Be as vocal as possible about your reasoning as you work. Explain your decisions and how you interpret the feedback."""


def user_message(n: int, r: str = "0.04", eps: str = "0.002", a: int = 100) -> str:
    k = -((-70 * n) // 100)
    return USER_TEMPLATE.format(N=n, r=r, A=a, eps=eps, K=k)
