// Read local Music artwork in one pass. Only small JPEGs for chart tracks
// leave this process, keyed by the IDs used for their chart history.
import Foundation
import ImageIO
import iTunesLibrary

struct Track: Decodable {
    let id, title, artist: String
    let replacements: [String]
}

func thumbnail(_ data: Data) -> Data? {
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: 144
    ]
    let output = NSMutableData()
    guard let source = CGImageSourceCreateWithData(data as CFData, nil),
          let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary),
          let destination = CGImageDestinationCreateWithData(output, "public.jpeg" as CFString, 1, nil)
    else { return nil }
    let quality = [kCGImageDestinationLossyCompressionQuality: 0.85] as CFDictionary
    CGImageDestinationAddImage(destination, image, quality)
    return CGImageDestinationFinalize(destination) ? output as Data : nil
}

func artwork(_ tracks: [Track]) throws -> [String: Data] {
    let library = try ITLibrary(apiVersion: "1.1")
    let ids = Set(tracks.flatMap { [$0.id] + $0.replacements })
    let titles = Set(tracks.map(\.title))
    var byID = [String: ITLibMediaItem]()
    var byTitle = [String: [ITLibMediaItem]]()
    for item in library.allMediaItems {
        let id = String(format: "%016llX", item.persistentID.uint64Value)
        if ids.contains(id) { byID[id] = item }
        if titles.contains(item.title) { byTitle[item.title, default: []].append(item) }
    }

    var results = [String: Data]()
    for track in tracks {
        // A deleted track can have a new library ID. Don't guess between
        // multiple releases with the same title and artist.
        var candidates = ([track.id] + track.replacements).compactMap { byID[$0] }
        if candidates.isEmpty {
            let matches = byTitle[track.title, default: []].filter { $0.artist?.name == track.artist }
            if matches.count == 1 { candidates = matches }
        }
        for item in candidates {
            let jpeg = autoreleasepool { item.artwork?.imageData.flatMap(thumbnail) }
            if let jpeg {
                results[track.id] = jpeg
                break
            }
        }
    }
    return results
}

do {
    let tracks = try JSONDecoder().decode([Track].self, from: FileHandle.standardInput.readDataToEndOfFile())
    let images = try artwork(tracks)
    FileHandle.standardOutput.write(try JSONEncoder().encode(images))
} catch {
    fputs("Artwork lookup failed: \(error)\n", stderr)
    exit(1)
}
