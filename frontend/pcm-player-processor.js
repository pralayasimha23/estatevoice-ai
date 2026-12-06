/**
 * AudioWorkletProcessor Ring-Buffer Player for smooth 24kHz PCM playback.
 * Supports instant barge-in clearing when the user interrupts mid-sentence.
 */
class PcmPlayerProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ringSize = 24000 * 30; // 30s ring buffer at 24kHz
    this.ring = new Float32Array(this.ringSize);
    this.writeIdx = 0;
    this.readIdx = 0;
    this.buffered = 0;

    this.port.onmessage = (event) => {
      if (event.data && event.data.command === "clear") {
        this.writeIdx = 0;
        this.readIdx = 0;
        this.buffered = 0;
        return;
      }
      if (event.data instanceof ArrayBuffer) {
        const int16 = new Int16Array(event.data);
        for (let i = 0; i < int16.length; i++) {
          this.ring[this.writeIdx] = int16[i] / 32768.0;
          this.writeIdx = (this.writeIdx + 1) % this.ringSize;
          if (this.buffered < this.ringSize) {
            this.buffered++;
          } else {
            this.readIdx = (this.readIdx + 1) % this.ringSize;
          }
        }
      }
    };
  }

  process(inputs, outputs) {
    const output = outputs[0];
    if (!output || output.length === 0) return true;
    const outChannel = output[0];

    for (let i = 0; i < outChannel.length; i++) {
      if (this.buffered > 0) {
        outChannel[i] = this.ring[this.readIdx];
        this.readIdx = (this.readIdx + 1) % this.ringSize;
        this.buffered--;
      } else {
        outChannel[i] = 0;
      }
    }
    return true;
  }
}

registerProcessor("pcm-player-processor", PcmPlayerProcessor);
