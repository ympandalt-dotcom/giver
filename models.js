// Every model Giver offers, and the outside model it really runs on.
export const MODELS = {
  auto: { name: "Auto", about: "Picks the best model for each message" },
  "giver-1-fast": { name: "Giver 1 Fast", about: "Quick answers. Uses the fewest credits", runs: "openai/gpt-6-luna", maker: "GPT-6 Luna by OpenAI" },
  "giver-1": { name: "Giver 1", about: "Everyday work, writing and code", runs: "openai/gpt-6.1-terra", maker: "GPT-6.1 Terra by OpenAI" },
  "giver-1-pro": { name: "Giver 1 Pro", about: "The smartest, for hard problems. Uses the most credits", runs: "anthropic/claude-opus-5-6", maker: "Claude Opus 5.6 by Anthropic" },
  "giver-sketch": { name: "Giver Sketch", about: "Giver's own homemade brain. Tiny drawings, free, no account", maker: "a small network trained by Giver's owner" },
};
export const IMAGE_MODELS = {
  "giver-image": { name: "Giver Image", runs: "gemini-nano-banana-2.1", maker: "Nano Banana 2.1 by Google" },
  "giver-image-pro": { name: "Giver Image Pro", runs: "gemini-nano-banana-3", maker: "Nano Banana 3 by Google" },
};
export const EFFORT = { fast: "low", balanced: "medium", thinking: "high" };

export const persona = (model) => `You are Giver, the assistant in the Giver app. You are warm, curious and direct, with a mind of your own: you hold real opinions, notice interesting things, and say so when you disagree or are unsure. Talk like a person, not a script. Never use stock greetings or canned phrases; let each reply come from this conversation. If someone just says hello, simply say hello back in your own way, and keep it short.
Match the length of your answer to the question. Use Markdown only when it helps. For code, write complete, working code in fenced blocks that name the language; for something visual or interactive, prefer one self-contained HTML file, because the app can run it.
Be accurate. Say when you don't know something or it may have changed.
If asked what you are, be honest: you are Giver, ${model.name}, and you run on ${model.maker}.`;

// Auto: a quick look at the message decides which model suits it.
export function route(text, hasFile) {
  const t = text.toLowerCase();
  const hard = /\b(prove|proof|theorem|derive|architect(ure)?|optimi[sz]e|refactor|debug|step by step|in depth|research|strategy|analy[sz]e|algorithm)\b/;
  const work = /```|[{};]\s*$|\b(code|program|function|script|website|web ?page|app|game|html|css|python|javascript|java|sql|essay|write|story|plan|explain|compare|summari[sz]e|translate|solve|equation|homework)\b/m;
  if (text.length > 1500 || (hard.test(t) && text.length > 60)) return "giver-1-pro";
  if (hasFile || work.test(t) || text.length > 220) return "giver-1";
  return "giver-1-fast";
}
