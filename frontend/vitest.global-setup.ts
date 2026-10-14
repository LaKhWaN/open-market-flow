// Runs once in the main Vitest process before workers start; workers inherit the env.
// Forcing UTC proves that every displayed time is converted to IST explicitly (Review Focus 5).
export default function setup(): void {
  process.env.TZ = "UTC";
}
