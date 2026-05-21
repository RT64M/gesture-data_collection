You are evaluating a multimodal gesture-intention task.

Inputs:
- A 3-second gesture video.
- A screenshot of an interface containing people with categories.

Task:
Infer the user's intended operation from the gesture and the screenshot.

Sample context:
- sample_id: $sample_id
- system_os: $system_os

Return strict JSON only:
{
  "gesture_description": "short description of the visible gesture",
  "predicted_intent": "the intended interface operation",
  "confidence": 0.0
}
