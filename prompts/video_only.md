You are evaluating a gesture-intention task.

Input:
- A 3-second gesture video.

Task:
Infer one likely computer-operation intent expressed by the gesture. Do not rely on a screenshot; no screenshot is provided.

Sample context:
- sample_id: $sample_id
- system_os: $system_os

Return strict JSON only:
{
  "predicted_intent": "the intended computer operation",
  "confidence": 0.0
}
