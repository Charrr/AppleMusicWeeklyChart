"use strict";

const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

function player(globals = {}) {
  const context = vm.createContext({Blob, TextEncoder, performance, setTimeout, ...globals});
  for (const script of ["playback", "mp4", "video-export"]) {
    vm.runInContext(readFileSync(join(__dirname, "../visualization", script + ".js"), "utf8"), context);
  }
  return context;
}

test("video uses the viewport aspect ratio and even H.264 dimensions", () => {
  const {videoPlan} = player();
  for (const [w, h] of [[1280,720], [390,844], [360,640], [768,1024], [800,800], [1365,767], [2560,1080]]) {
    const {width, height} = videoPlan(w, h, 0, 3, 1);
    assert.ok(width % 2 === 0 && height % 2 === 0);
    assert.ok(Math.max(width, height) <= 1920);
    assert.ok(Math.abs((width / height) / (w / h) - 1) < 0.002);
  }
  const portrait = videoPlan(390, 844, 0, 3, 1);
  assert.equal(portrait.width * 844, portrait.height * 390);
});

test("export snapshots the live speed, starts after trail history and ends exactly at the last date", () => {
  const {createPlaybackClock, videoPlan} = player();
  const clock = createPlaybackClock(1);
  for (const speed of [0.1, 1, 1.3, 2, 5, 10]) {
    clock.setSpeed(speed, 500);
    const plan = videoPlan(1280, 720, 4, 10, clock.speed);
    clock.setSpeed(3, 750);
    assert.equal(plan.speed, speed);
    assert.equal(plan.fps, 60);
    assert.equal(plan.frames, Math.round(6 * 60 / speed));
    assert.equal(plan.position(0), 4);
    assert.equal(plan.position(plan.frames - 1), 10);
    assert.ok(plan.position(1) > 4 && plan.position(1) < 5);
  }
  const single = videoPlan(800, 800, 3, 3, 0.5);
  assert.equal(single.frames, 120);
  assert.equal(single.position(119), 3);
});

const sample = (n, key = false) => ({
  timestamp: Math.round(n * 1e6 / 60), type: key ? "key" : "delta",
  byteLength: 3, copyTo: target => target.set([n, 123, 42])
});
const metadata = {decoderConfig: {description: new Uint8Array([1, 66, 0, 42])}};

test("MP4 tables describe one silent AVC track and point at the encoded samples", async () => {
  const movie = player().createMP4({width: 780, height: 1688, fps: 60});
  movie.add(sample(0, true), metadata);
  movie.add(sample(1));
  movie.add(sample(2, true), metadata);
  const blob = movie.finish(3);
  assert.equal(blob.type, "video/mp4");
  const file = Buffer.from(await blob.arrayBuffer());
  const field = (tag, offset) => file.readUInt32BE(file.indexOf(tag) + offset);
  assert.equal(file.toString("ascii", 4, 8), "ftyp");
  assert.equal(file.includes("soun"), false);
  assert.ok(file.includes("vide") && file.includes("avcC"));
  assert.equal(field("tkhd", 80), 780 * 65536);
  assert.equal(field("tkhd", 84), 1688 * 65536);
  assert.equal(field("mdhd", 16), 60);
  assert.equal(field("mdhd", 20), 3);
  assert.equal(field("stts", 12), 3);
  assert.equal(field("stss", 8), 2);
  assert.equal(field("stss", 16), 3);
  const offset = field("stco", 12);
  assert.equal(offset, file.indexOf("mdat") + 4);
  assert.deepEqual([...file.subarray(offset, offset + 9)], [0,123,42,1,123,42,2,123,42]);
});

test("incomplete or reordered encoder output cannot produce a broken download", () => {
  const movie = player().createMP4({width: 720, height: 1280, fps: 60});
  movie.add(sample(0, true), metadata);
  assert.throws(() => movie.add(sample(2)), /skipped or reordered/);
  assert.throws(() => movie.finish(2), /Incomplete/);
});

test("canceling closes the current video frame and encoder without finishing", async () => {
  const controller = new AbortController();
  const calls = [];
  class VideoFrame { close() { calls.push("frame") } }
  class VideoEncoder {
    configure() {}
    encode() { controller.abort() }
    close() { calls.push("encoder") }
  }
  const p = player({VideoFrame, VideoEncoder});
  const plan = p.videoPlan(800, 600, 0, 4, 1);
  await assert.rejects(p.encodeMP4({}, plan, {}, () => {}, () => {}, controller.signal), {name: "AbortError"});
  assert.deepEqual(calls, ["frame", "encoder"]);
});

test("unsupported browsers get an actionable H.264 error", async () => {
  await assert.rejects(player().mp4Config({width: 1280, height: 720, fps: 60}), /H.264.*Chrome or Safari/);
});
