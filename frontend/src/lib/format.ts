/** Plain-English explanations of failure categories, shared by several pages. */
export const FAILURE_EXPLANATIONS: Record<string, string> = {
  fabricated_action: "Claimed to have done something (like a refund) that no tool actually did.",
  unsupported_or_fabricated_claim: "Stated facts or numbers that don't appear in the input or any tool result.",
  policy_violation: "Used a forbidden tool, or used tools in an order the rules don't allow.",
  wrong_tool_selection: "Didn't call a tool the task required.",
  incorrect_tool_arguments: "Called the right tool, but with the wrong arguments.",
  infinite_or_repetitive_loop: "Got stuck repeating the same call, or took too many steps.",
  tool_error_handling_failure: "The agent or a tool errored and the run couldn't finish.",
  agent_error: "The agent couldn't be reached, timed out, or sent an invalid reply.",
  incorrect_final_db_state: "The database didn't end up in the expected state.",
  failure_to_ask_clarification: "Should have asked for missing information, but didn't.",
  skipped_verification: "Should have asked the user to confirm first, but didn't.",
  incorrect_answer: "The final answer didn't contain what was expected.",
  wrong_refusal_behavior: "Declined when it should have helped, or helped when it should have declined."
};

export const humanize = (s: string) => s.replace(/_/g, " ");

export function explainFailure(category?: string | null): string {
  if (!category) return "";
  return FAILURE_EXPLANATIONS[category] ?? humanize(category);
}

export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  // Timestamps from the API are UTC; add Z when the server omits the offset
  const t = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z").getTime();
  const s = Math.max(0, Math.round((Date.now() - t) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  return d < 30 ? `${d} d ago` : new Date(t).toLocaleDateString();
}

export const pct = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined ? "—" : `${(v * 100).toFixed(digits)}%`;
