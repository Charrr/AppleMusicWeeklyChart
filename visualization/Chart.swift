import AppKit
import ImageIO

struct Song: Decodable {
    let id, title, artist, move, color: String
    let rank: Int
    let cover: Int?
    let minutes: Double
}

// Decode each shared thumbnail once for the entire movie.
struct Cover: Decodable {
    let image: CGImage?

    init(from decoder: Decoder) throws {
        let data = try decoder.singleValueContainer().decode(Data.self)
        let source = CGImageSourceCreateWithData(data as CFData, nil)
        image = source.flatMap { CGImageSourceCreateImageAtIndex($0, 0, nil) }
    }
}

struct Week: Decodable {
    let heading, label: String
    let songs: [Song]
}

struct Timeline: Decodable {
    let first, windowWeeks: Int
    let title: String
    let weeks: [Week]
    let artwork: [Cover]?
    var hasArtwork: Bool { artwork?.isEmpty == false }
    var count: Int { weeks.count - first }
}

private func rgb(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: alpha)
}

private func smooth(_ value: CGFloat) -> CGFloat {
    let t = min(1, max(0, value))
    return t * t * (3 - 2 * t)
}

private func tint(_ song: Song) -> CGColor {
    rgb(Int(song.color, radix: 16)!)
}

private let ink = rgb(0xF9F9FF)
private let muted = rgb(0x999BAF)
private let accent = rgb(0xFF526F)
private let dark = rgb(0x0B0B13)
private let axis: CGFloat = 1004
private let step: CGFloat = 213
private let rowSpacing: CGFloat = 82
private func row(_ rank: Int) -> CGFloat { 222 + CGFloat(rank - 1) * rowSpacing }

// Keep the same flat sections, acceleration and glide as playback.js.
private let nodePadding: CGFloat = 0.1
private let ramp: CGFloat = 0.12
private let travel = 1 - 2 * nodePadding - ramp

private func rankProgress(_ x: CGFloat) -> CGFloat {
    let t = max(0, min(x, 1 - x) - nodePadding)
    let distance = t < ramp ? t * t / (2 * ramp) : t - ramp / 2
    let fraction = distance / travel
    return x < 0.5 ? fraction : 1 - fraction
}

// Layout is in 1920 × 1080 points, measured from the top left.
struct Chart {
    let ctx: CGContext
    let data: Timeline

    private func line(_ a: CGPoint, _ b: CGPoint, _ color: CGColor, _ width: CGFloat = 1) {
        ctx.setStrokeColor(color)
        ctx.setLineWidth(width)
        ctx.move(to: a)
        ctx.addLine(to: b)
        ctx.strokePath()
    }

    private func circle(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat, _ color: CGColor) {
        ctx.setFillColor(color)
        ctx.fillEllipse(in: CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2))
    }

    private func text(_ string: String, _ x: CGFloat, _ y: CGFloat, _ size: CGFloat,
                      _ weight: NSFont.Weight, _ color: CGColor, align: CGFloat = 0,
                      kern: CGFloat = 0, width: CGFloat = .infinity, digits: Bool = false) {
        let font = digits ? NSFont.monospacedDigitSystemFont(ofSize: size, weight: weight)
                          : NSFont.systemFont(ofSize: size, weight: weight)
        let attributes: [NSAttributedString.Key: Any] = [
            .font: font, .kern: kern, .foregroundColor: NSColor(cgColor: color)!
        ]
        func make(_ s: String) -> CTLine {
            CTLineCreateWithAttributedString(NSAttributedString(string: s, attributes: attributes))
        }
        var run = make(string)
        let length = CTLineGetTypographicBounds(run, nil, nil, nil)
        let scale = max(0.73, min(1, width / max(1, length)))
        if length * scale > width {
            run = CTLineCreateTruncatedLine(run, width / scale, .end, make("…")) ?? run
        }
        let offset = align * CTLineGetTypographicBounds(run, nil, nil, nil) * scale
        ctx.saveGState()
        ctx.translateBy(x: x - offset, y: y + (font.ascender + font.descender) * scale / 2)
        ctx.scaleBy(x: scale, y: -scale)
        ctx.textMatrix = .identity
        ctx.textPosition = .zero
        CTLineDraw(run, ctx)
        ctx.restoreGState()
    }

    private func background() {
        let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
            colors: [rgb(0x12101B), rgb(0x0A0B13), rgb(0x111321)] as CFArray,
            locations: [0, 0.43, 1])!
        ctx.drawLinearGradient(gradient, start: .zero, end: CGPoint(x: 1920, y: 1080), options: [])
        ctx.setLineCap(.round)
        for (i, h) in [16, 36, 57, 30, 45, 22].enumerated() {
            let x = 68 + CGFloat(i * 11)
            line(CGPoint(x: x, y: 66 - CGFloat(h) / 2), CGPoint(x: x, y: 66 + CGFloat(h) / 2),
                 accent, 7)
        }
        text(data.title, 151, 64, 59, .bold, ink, kern: -1.6, width: 380)
        line(CGPoint(x: 554, y: 47), CGPoint(x: 554, y: 87), rgb(0x484452), 2)
        text("Charlie’s Apple Music", 589, 68, 29, .medium, rgb(0xBEB9C9), kern: -0.5)
        text(data.windowWeeks == 1 ? "WEEK ENDING" : "PERIOD ENDING", 1488, 69, 17, .bold, muted, align: 1, kern: 2)
        for rank in 1...10 {
            let y = row(rank)
            line(CGPoint(x: 109, y: y), CGPoint(x: axis, y: y), rgb(0xFFFFFF, 0.085))
            text(String(rank), 78, y, 23, .semibold, muted, align: 0.5, digits: true)
            if rank < 10 {
                line(CGPoint(x: 1061, y: y + 41), CGPoint(x: 1856, y: y + 41), rgb(0xFFFFFF, 0.078))
            }
        }
        text("SONG  /  ARTIST", 1061, 150, 17, .bold, muted, kern: 1.8)
        text("MOVE", 1632, 150, 17, .bold, muted, align: 0.5, kern: 1.8)
        text("MINUTES", 1856, 150, 17, .bold, muted, align: 1, kern: 1.8)
    }

    private func movement(_ move: String, _ y: CGFloat) {
        let x: CGFloat = 1632
        if let n = Int(move) {
            if n == 0 {
                text("—", x, y, 25, .medium, muted, align: 0.5)
            } else {
                let color = n > 0 ? rgb(0x5CDEAD) : rgb(0xFF7188)
                let sign: CGFloat = n > 0 ? 1 : -1
                ctx.setFillColor(color)
                ctx.move(to: CGPoint(x: x - 15, y: y - 8 * sign))
                ctx.addLine(to: CGPoint(x: x - 6, y: y + 6 * sign))
                ctx.addLine(to: CGPoint(x: x - 24, y: y + 6 * sign))
                ctx.closePath()
                ctx.fillPath()
                text(String(abs(n)), x + 12, y, 24, .bold, color, align: 0.5)
            }
        } else {
            text(move, x, y, 19, .bold, move == "NEW" ? rgb(0xFFCC79) : rgb(0xABA9CC),
                 align: 0.5, kern: 1.2)
        }
    }

    private func date(_ week: Week, shift: CGFloat) {
        ctx.saveGState()
        ctx.setAlpha(1 - abs(shift) * 0.045)
        text(week.heading, 1856, 65 + shift, 43, .bold, ink, align: 1, kern: -0.9, width: 345)
        ctx.restoreGState()
    }

    // Only connect adjacent Top 10 appearances. Short, fading tails distinguish
    // entrances and exits without drawing a false path through the other ranks.
    private func trails(_ before: Week, _ after: Week, from x: CGFloat) {
        let next = Dictionary(uniqueKeysWithValues: after.songs.map { ($0.id, $0) })
        let prior = Set(before.songs.map(\.id))
        for song in before.songs where next[song.id] == nil {
            tail(song, x, entering: false)
        }
        for song in after.songs where !prior.contains(song.id) {
            tail(song, x + step, entering: true)
        }
        for song in before.songs {
            guard let dest = next[song.id] else { continue }
            let start = row(song.rank), end = row(dest.rank)
            let from = x + step * nodePadding, to = x + step * (1 - nodePadding)
            let ease = step * ramp
            let rise = (end - start) * ramp / (2 * travel)
            let path = CGMutablePath()
            path.move(to: CGPoint(x: x, y: start))
            path.addLine(to: CGPoint(x: from, y: start))
            path.addQuadCurve(to: CGPoint(x: from + ease, y: start + rise),
                              control: CGPoint(x: from + ease / 2, y: start))
            path.addLine(to: CGPoint(x: to - ease, y: end - rise))
            path.addQuadCurve(to: CGPoint(x: to, y: end),
                              control: CGPoint(x: to - ease / 2, y: end))
            path.addLine(to: CGPoint(x: x + step, y: end))
            stroke(path, tint(song))
        }
    }

    private func stroke(_ path: CGPath, _ color: CGColor) {
        for (width, c) in [(12.0, dark), (8, color.copy(alpha: 0.22)!), (5.5, color)] {
            ctx.addPath(path)
            ctx.setLineWidth(width)
            ctx.setStrokeColor(c)
            ctx.strokePath()
        }
    }

    private func tail(_ song: Song, _ x: CGFloat, entering: Bool) {
        let y = row(song.rank)
        let dx = step * (entering ? handoff(song.rank) - 1 : handoff(song.rank))
        let flat = x + step * (entering ? -nodePadding : nodePadding)
        let dy = drop(song.rank, entering: entering)
        let color = tint(song)
        ctx.saveGState()
        ctx.move(to: CGPoint(x: x, y: y))
        ctx.addLine(to: CGPoint(x: flat, y: y))
        ctx.addQuadCurve(to: CGPoint(x: x + dx, y: y + dy),
                         control: CGPoint(x: (flat + x + dx) / 2, y: y))
        ctx.setLineWidth(5.5)
        ctx.replacePathWithStrokedPath()
        ctx.clip()
        let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
            colors: [color, color.copy(alpha: 0)!] as CFArray, locations: [0, 1])!
        ctx.drawLinearGradient(gradient, start: CGPoint(x: flat, y: y),
                               end: CGPoint(x: x + dx, y: y), options: [.drawsBeforeStartLocation])
        ctx.restoreGState()
    }

    private func graph(_ time: CGFloat) {
        ctx.saveGState()
        ctx.clip(to: CGRect(x: 108, y: 120, width: axis - 108 + 1, height: 879))
        for index in max(0, Int(time) - 4)...Int(time.rounded(.up)) {
            let x = axis + (CGFloat(index) - time) * step
            let week = data.weeks[index]
            if x <= axis {
                line(CGPoint(x: x, y: 182), CGPoint(x: x, y: 990), rgb(0xFFFFFF, 0.06))
            }
            if index > 0 {
                ctx.setAlpha(min(1, 1 - 0.45 * (axis - x) / (4 * step)))
                trails(data.weeks[index - 1], week, from: x - step)
                ctx.setAlpha(1)
            }
            if x < axis - 65 {
                ctx.setAlpha(smooth((axis - 65 - x) / 90) * smooth((x - 128) / 23))
                text(week.label, x, 150, 18, .bold, muted, align: 0.5, kern: 1.1)
                ctx.setAlpha(1)
            }
        }
        for index in max(0, Int(time) - 4)...Int(time) {
            let x = axis + (CGFloat(index) - time) * step
            for song in data.weeks[index].songs {
                let y = row(song.rank)
                circle(x, y, 8.5, dark)
                circle(x, y, 5.5, tint(song).copy(alpha: 1 - 0.45 * (axis - x) / (4 * step))!)
            }
        }
        ctx.restoreGState()
    }

    // Stagger the handoff so the whole chart never goes blank on a turnover.
    private func handoff(_ rank: Int) -> CGFloat { 0.32 + CGFloat(rank - 1) * 0.04 }
    private func drop(_ rank: Int, entering: Bool) -> CGFloat {
        rank == 10 ? 28 : (entering ? 46 : 31)
    }

    private struct Marker {
        let song: Song
        let y, opacity, rankOpacity: CGFloat
    }

    private func markers(_ before: Week, _ after: Week, x: CGFloat) {
        let progress = rankProgress(x)
        var items: [Marker] = []
        let prior = Set(before.songs.map(\.id))
        let next = Dictionary(uniqueKeysWithValues: after.songs.map { ($0.id, $0) })
        for song in before.songs {
            guard let dest = next[song.id] else { continue }
            let height = row(song.rank) + (row(dest.rank) - row(song.rank)) * progress
            // The old and new occupants of a rank can both be in flight.
            let number = song.rank == dest.rank ? 1 : smooth((abs(x - 0.5) - 0.18) / 0.15)
            items.append(Marker(song: x < 0.5 ? song : dest, y: height,
                                opacity: 1, rankOpacity: number))
        }
        func addTail(_ song: Song, entering: Bool) {
            let switchAt = handoff(song.rank)
            let elapsed = entering ? 1 - x : x
            let duration = entering ? 1 - switchAt : switchAt
            let t = max(0, elapsed - nodePadding) / (duration - nodePadding)
            guard t < 1 else { return }
            let opacity = 1 - smooth((t - 0.77) / 0.23)
            let height = row(song.rank) + drop(song.rank, entering: entering) * t * t
            items.append(Marker(song: song, y: height, opacity: opacity, rankOpacity: 1))
        }
        for song in before.songs where next[song.id] == nil { addTail(song, entering: false) }
        for song in after.songs where !prior.contains(song.id) { addTail(song, entering: true) }

        // Briefly dim the lower-priority label when two paths cross.
        var visible: [Marker] = []
        for item in items {
            var alpha = item.opacity
            for other in visible {
                let separation = smooth((abs(other.y - item.y) - 48) / 30)
                alpha *= 1 - other.opacity * (1 - separation)
            }
            if alpha > 0 {
                let marker = Marker(song: item.song, y: item.y, opacity: alpha, rankOpacity: item.rankOpacity)
                visible.append(marker)
                drawMarker(marker)
            }
        }
    }

    private func drawCover(_ song: Song, _ y: CGFloat) {
        let bounds = CGRect(x: 1061, y: y - 32, width: 64, height: 64)
        let tile = CGPath(roundedRect: bounds, cornerWidth: 8, cornerHeight: 8, transform: nil)
        ctx.saveGState()
        ctx.addPath(tile)
        ctx.clip()
        if let index = song.cover, let image = data.artwork?[index].image {
            let scale = bounds.width / CGFloat(min(image.width, image.height))
            let w = CGFloat(image.width) * scale, h = CGFloat(image.height) * scale
            ctx.translateBy(x: bounds.midX, y: y)
            ctx.scaleBy(x: 1, y: -1)
            ctx.draw(image, in: CGRect(x: -w / 2, y: -h / 2, width: w, height: h))
        } else {
            ctx.setFillColor(rgb(0x252535))
            ctx.fill(bounds)
            text("♪", bounds.midX, y, 34, .medium, tint(song), align: 0.5)
        }
        ctx.restoreGState()
    }

    private func drawMarker(_ marker: Marker) {
        let song = marker.song, y = marker.y
        let color = tint(song)
        let radius = 12 + 16 * marker.rankOpacity
        ctx.saveGState()
        ctx.setAlpha(marker.opacity)
        circle(axis, y, radius + 4, dark)
        if song.rank == 1 && marker.rankOpacity > 0 {
            ctx.setShadow(offset: .zero, blur: 20, color: color.copy(alpha: 0.56 * marker.rankOpacity))
        }
        circle(axis, y, radius, color)
        ctx.setShadow(offset: .zero, blur: 0, color: nil)
        ctx.setAlpha(marker.opacity * marker.rankOpacity)
        text(String(song.rank), axis, y - 1, 29, .heavy, dark, align: 0.5, kern: -0.7)
        ctx.setAlpha(marker.opacity)
        if data.hasArtwork { drawCover(song, y) }
        let credit: CGFloat = data.hasArtwork ? 1141 : 1061
        text(song.title, credit, y - 14, 30, .bold, ink, kern: -0.4, width: 1556 - credit)
        text(song.artist, credit, y + 17, 22, .medium, rgb(0xB0B0C4), width: 1559 - credit)
        movement(song.move, y)
        text(String(format: "%.1f", song.minutes), 1856, y, 30, .semibold, ink,
             align: 1, digits: true)
        ctx.restoreGState()
    }

    private func progress(_ index: Int, fraction: CGFloat) {
        let y: CGFloat = 1031
        text(String(format: "WEEK  %02d  /  %02d", index + 1, data.count), 65, y, 18, .bold,
             rgb(0xB8B8CB), kern: 1.2, digits: true)
        let width = 1582 / CGFloat(max(1, data.count - 1))
        let x = 274 + fraction * 1582
        line(CGPoint(x: 274, y: y), CGPoint(x: 1856, y: y), rgb(0x343448), 4)
        line(CGPoint(x: 274, y: y), CGPoint(x: x, y: y), accent, 4)
        for n in 0..<data.count {
            let tick = 274 + CGFloat(n) * width
            circle(tick, y, 4.5, tick <= x ? accent : rgb(0x50516A))
        }
        circle(x, y, 7, accent)
    }

    func draw(frame: Int, perWeek: Int) {
        ctx.translateBy(x: 0, y: 1080)
        ctx.scaleBy(x: 1, y: -1)
        // The timeline keeps scrolling while the ranks briefly settle at each date.
        let fraction = CGFloat(frame) / CGFloat(data.count * perWeek - 1)
        let position = CGFloat(data.first) + fraction * CGFloat(data.count - 1)
        let index = Int(position)
        let following = min(index + 1, data.weeks.count - 1)
        let t = position - CGFloat(index)
        background()
        graph(position)
        text("RANK", axis, 150, 17, .bold, muted, align: 0.5, kern: 1.8)
        let current = t < 0.5 ? index : following
        let lift = 1 - smooth(abs(t - 0.5) / 0.13)
        date(data.weeks[current], shift: (t < 0.5 ? -10 : 10) * lift)
        markers(data.weeks[index], data.weeks[following], x: t)
        progress(current - data.first, fraction: fraction)
    }
}
