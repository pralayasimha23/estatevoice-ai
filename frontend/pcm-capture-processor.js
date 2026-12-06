/**
 * AudioWorkletProcessor for low-latency microphone capture.
 * Uses continuous phase-accurate linear interpolation from browser hardware
 * sampleRate (e.g. 48kHz/44.1kHz) to 16kHz 16-bit mono PCM with zero dropped samples.
 */
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.srcBuffer = [];
    this.srcPos = 0;
    this.outBuffer = [];
    this.chunkSize = 512; // 32ms at 16kHz for immediate VAD & low latency
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0) return true;
    const channel = input[0];
    if (!channel || channel.length === 0) return true;

    let sumSq = 0;
    for (let i = 0; i < channel.length; i++) {
      const s = channel[i];
      sumSq += s * s;
      this.srcBuffer.push(s);
    }
    const rms = Math.sqrt(sumSq / channel.length);

    const ratio = sampleRate / this.targetRate;
    if (Math.abs(ratio - 1.0) < 0.01) {
      while (this.srcBuffer.length > 0) {
        this.outBuffer.push(this.srcBuffer.shift());
      }
      this.srcPos = 0;
    } else {
      while (this.srcPos + 1 < this.srcBuffer.length) {
        const i0 = Math.floor(this.srcPos);
        const frac = this.srcPos - i0;
        const sample = this.srcBuffer[i0] * (1 - frac) + this.srcBuffer[i0 + 1] * frac;
        this.outBuffer.push(sample);
        this.srcPos += ratio;
      }
      const consumed = Math.floor(this.srcPos);
      if (consumed > 0) {
        this.srcBuffer.splice(0, consumed);
        this.srcPos -= consumed;
      }
    }

    while (this.outBuffer.length >= this.chunkSize) {
      const slice = this.outBuffer.splice(0, this.chunkSize);
      const pcm16 = new Int16Array(slice.length);
      for (let i = 0; i < slice.length; i++) {
        const s = Math.max(-1, Math.min(1, slice[i]));
        pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      this.port.postMessage(
        { type: "audio", pcm: pcm16.buffer, rms },
        [pcm16.buffer]
      );
    }
    return true;
  }
}

registerProcessor("pcm-capture-processor", PcmCaptureProcessor);
