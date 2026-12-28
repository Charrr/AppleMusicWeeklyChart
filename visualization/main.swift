// Render directly to a video-only H.264 stream. The Python entry point supplies
// the timeline on stdin and a temporary MP4 destination as the only argument.
import AVFoundation

let fps: Int32 = 60
let framesPerWeek = Int(fps) * 3
let width = 1920
let height = 1080

enum RenderError: Error {
    case unableToEncodeVideo, unavailablePixelBuffer, invalidTimeline
}

func drawFrame(_ frame: Int, _ data: Timeline, _ pool: CVPixelBufferPool) throws -> CVPixelBuffer {
    var pixelBuffer: CVPixelBuffer?
    guard CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pixelBuffer) == kCVReturnSuccess,
          let buffer = pixelBuffer,
          CVPixelBufferLockBaseAddress(buffer, []) == kCVReturnSuccess
    else { throw RenderError.unavailablePixelBuffer }
    defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
    guard let ctx = CGContext(data: CVPixelBufferGetBaseAddress(buffer), width: width, height: height,
                              bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
                              space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue |
                                          CGBitmapInfo.byteOrder32Little.rawValue)
    else { throw RenderError.unavailablePixelBuffer }
    Chart(ctx: ctx, data: data).draw(frame: frame, perWeek: framesPerWeek)
    return buffer
}

func render(_ data: Timeline, to output: URL) async throws {
    guard data.count > 0 else { throw RenderError.invalidTimeline }
    let writer = try AVAssetWriter(outputURL: output, fileType: .mp4)
    let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
        AVVideoCodecKey: AVVideoCodecType.h264,
        AVVideoWidthKey: width, AVVideoHeightKey: height,
        AVVideoCompressionPropertiesKey: [
            AVVideoAverageBitRateKey: 12_000_000,
            AVVideoExpectedSourceFrameRateKey: fps,
            AVVideoMaxKeyFrameIntervalKey: framesPerWeek,
            AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel
        ]
    ])
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input,
        sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: width,
            kCVPixelBufferHeightKey as String: height
        ])
    guard writer.canAdd(input) else { throw RenderError.unableToEncodeVideo }
    writer.add(input)
    guard writer.startWriting() else { throw writer.error ?? RenderError.unableToEncodeVideo }
    writer.startSession(atSourceTime: .zero)
    guard let pool = adaptor.pixelBufferPool else { throw RenderError.unavailablePixelBuffer }
    for frame in 0..<(data.count * framesPerWeek) {
        while !input.isReadyForMoreMediaData {
            guard writer.status == .writing else { throw writer.error ?? RenderError.unableToEncodeVideo }
            try await Task.sleep(nanoseconds: 2_000_000)
        }
        if frame % framesPerWeek == 0 {
            let index = frame / framesPerWeek
            print("[\(index + 1)/\(data.count)] \(data.weeks[index + data.first].heading)")
            fflush(stdout)
        }
        try autoreleasepool {
            let buffer = try drawFrame(frame, data, pool)
            let pts = CMTime(value: Int64(frame), timescale: fps)
            guard adaptor.append(buffer, withPresentationTime: pts)
            else { throw writer.error ?? RenderError.unableToEncodeVideo }
        }
    }
    input.markAsFinished()
    await writer.finishWriting()
    guard writer.status == .completed else { throw writer.error ?? RenderError.unableToEncodeVideo }
}

do {
    let timeline = try JSONDecoder().decode(Timeline.self, from: FileHandle.standardInput.readDataToEndOfFile())
    try await render(timeline, to: URL(fileURLWithPath: CommandLine.arguments[1]))
} catch {
    fputs("Video export failed: \(error)\n", stderr)
    exit(1)
}
