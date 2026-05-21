You are evaluating a gesture-intention task.

Inputs:
- A screenshot of an interface containing people with categories.
- A gesture description produced from a 3-second video.

Gesture description:
$gesture_description

Sample context:
- sample_id: $sample_id
- system_os: $system_os

Infer the intended interface operation. Return strict JSON only:
{
  "predicted_intent": "the intended interface operation",
  "confidence": 0.0
}
