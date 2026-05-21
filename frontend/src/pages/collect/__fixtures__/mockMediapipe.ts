type DetectForVideoMock = (video: HTMLVideoElement, timestamp: number) => { landmarks?: Array<Array<{ x: number; y: number }>> };

export const FilesetResolver = {
  async forVisionTasks() {
    return {};
  },
};

export const HandLandmarker = {
  async createFromOptions() {
    return {
      detectForVideo(video: HTMLVideoElement, timestamp: number) {
        const detectForVideo = (globalThis as { __collectSessionDetectForVideo?: DetectForVideoMock }).__collectSessionDetectForVideo;
        return detectForVideo ? detectForVideo(video, timestamp) : { landmarks: [] };
      },
    };
  },
};
