export type AvatarPlan = {
  enabled: boolean;
  expression: string;
  motion?: string | null;
  display_text: string;
  duration_ms?: number | null;
};

export type AvatarEvent = {
  type: "avatar_plan";
  plan: AvatarPlan;
  created_at: string;
  server_running: boolean;
};

export class MockLive2DView {
  expression = "neutral";
  motion: string | null = null;
  displayText = "";
  visible = true;

  applyAvatarPlan(event: AvatarEvent): void {
    if (!event.plan.enabled) {
      return;
    }
    this.expression = event.plan.expression || "neutral";
    this.motion = event.plan.motion ?? null;
    this.displayText = event.plan.display_text || "";
    this.visible = true;
  }
}
