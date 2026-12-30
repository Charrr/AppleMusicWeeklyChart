"use strict";

// WebCodecs returns AVC samples, not a file. This writer is deliberately
// limited to one constant-rate, silent Baseline track (no reordered frames).
// Group samples in Blobs so long charts don't need a second movie-sized array.
function createMP4({width, height, fps}) {
  const sizes = [], keys = [], chunks = [];
  let config, bytes = 0, pending = [], pendingBytes = 0;
  function flush() {
    if (pending.length) chunks.push(new Blob(pending));
    pending = [];
    pendingBytes = 0;
  }
  function add(sample, metadata) {
    if (sample.timestamp !== Math.round(sizes.length * 1e6 / fps)) {
      throw new Error("The video encoder skipped or reordered a frame.");
    }
    const description = metadata?.decoderConfig?.description;
    if (description) {
      const next = new Uint8Array(description);
      if (config && (config.length !== next.length || next.some((b, i) => config[i] !== b))) {
        throw new Error("The video encoder changed format during export.");
      }
      config = next;
    }
    const data = new Uint8Array(sample.byteLength);
    sample.copyTo(data);
    sizes.push(data.length);
    if (sample.type === "key") keys.push(sizes.length);
    bytes += data.length;
    if (bytes + 8 > 0xffffffff) throw new Error("This MP4 exceeds 4 GB. Try a faster speed or fewer dates.");
    pending.push(data);
    pendingBytes += data.length;
    if (pendingBytes >= 4 * 1024 * 1024) flush();
  }

  const zeros = n => new Uint8Array(n);
  const ascii = s => new TextEncoder().encode(s);
  function integers(numbers) {
    const view = new DataView(new ArrayBuffer(4 * numbers.length));
    numbers.forEach((n, i) => view.setUint32(4 * i, n));
    return view.buffer;
  }
  const u32 = (...args) => integers(args);
  const u16 = (...args) => new Uint8Array(args.flatMap(n => [n >> 8, n]));
  function box(type, ...parts) {
    const body = new Blob(parts);
    return new Blob([u32(body.size + 8), ascii(type), body]);
  }
  const full = (type, ...parts) => box(type, u32(0), ...parts);

  function finish(frames) {
    if (!config || keys[0] !== 1 || sizes.length !== frames) throw new Error("Incomplete H.264 video.");
    flush();
    const ftyp = box("ftyp", ascii("isom"), u32(512), ascii("isomiso2avc1mp41"));
    const matrix = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30);
    const mvhd = full("mvhd", u32(0, 0, fps, frames, 65536), u16(256), zeros(10), matrix, zeros(24), u32(2));
    const tkhd = box("tkhd", u32(3, 0, 0, 1, 0, frames), zeros(16), matrix, u32(width << 16, height << 16));
    const mdhd = full("mdhd", u32(0, 0, fps, frames), u16(0x55c4, 0)); // language "und"
    const hdlr = full("hdlr", u32(0), ascii("vide"), zeros(12), ascii("Video\0"));
    const dinf = box("dinf", full("dref", u32(1), box("url ", u32(1))));
    const avc1 = box("avc1", zeros(6), u16(1), zeros(16), u16(width, height),
      u32(72 << 16, 72 << 16, 0), u16(1), zeros(32), u16(24, 65535), box("avcC", config));
    // One contiguous chunk, one tick per frame. Offsets point past the mdat header.
    const stbl = box("stbl", full("stsd", u32(1), avc1), full("stts", u32(1, frames, 1)),
      full("stss", u32(keys.length), integers(keys)), full("stsc", u32(1, 1, frames, 1)),
      full("stsz", u32(0, frames), integers(sizes)), full("stco", u32(1, ftyp.size + 8)));
    const minf = box("minf", box("vmhd", u32(1), zeros(8)), dinf, stbl);
    const moov = box("moov", mvhd, box("trak", tkhd, box("mdia", mdhd, hdlr, minf)));
    return new Blob([ftyp, u32(bytes + 8), ascii("mdat"), ...chunks, moov], {type: "video/mp4"});
  }
  return {add, finish};
}

async function mp4Config({width, height, fps}) {
  const config = {
    codec: "avc1.42002a", avc: {format: "avc"}, width, height,
    framerate: fps, bitrate: Math.round(width * height * 6), latencyMode: "quality"
  };
  if (!globalThis.VideoEncoder || !globalThis.VideoFrame || !(await VideoEncoder.isConfigSupported(config)).supported) {
    throw new Error("H.264 export is unavailable here. Try opening the player in Chrome or Safari.");
  }
  return config;
}

async function encodeMP4(canvas, plan, config, paint, progress, signal) {
  const {fps, frames} = plan;
  const file = createMP4(plan);
  let failure;
  const encoder = new VideoEncoder({
    output(sample, metadata) {
      try { file.add(sample, metadata) } catch (error) { failure ??= error }
    },
    error(error) { failure ??= error }
  });
  const timestamp = i => Math.round(i * 1e6 / fps);
  try {
    encoder.configure(config);
    let lastYield = performance.now();
    for (let i = 0; i < frames; i++) {
      // Keep at most a handful of uncompressed frames queued. Yield even if
      // hardware keeps up, so the cancel button and progress stay responsive.
      if (encoder.encodeQueueSize >= 5 || performance.now() - lastYield > 50) {
        progress(i / frames);
        do {
          await new Promise(resolve => setTimeout(resolve, 0));
          signal.throwIfAborted();
        } while (!failure && encoder.encodeQueueSize >= 5);
        lastYield = performance.now();
      }
      signal.throwIfAborted();
      if (failure) throw failure;
      paint(plan.position(i));
      const frame = new VideoFrame(canvas, {timestamp: timestamp(i), duration: timestamp(i + 1) - timestamp(i)});
      try { encoder.encode(frame, {keyFrame: i % (fps * 2) === 0}) }
      finally { frame.close() }
    }
    await encoder.flush();
    signal.throwIfAborted();
    if (failure) throw failure;
    return file.finish(frames);
  } finally {
    if (encoder.state !== "closed") encoder.close();
  }
}
