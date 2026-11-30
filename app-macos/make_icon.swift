import AppKit

// B · orbit on the near-black tile. Deterministic: no random dots.
let size = 1024
guard CommandLine.arguments.count > 1 else {
    FileHandle.standardError.write(Data("usage: make_icon <out.png>\n".utf8))
    exit(2)
}
let output = URL(fileURLWithPath: CommandLine.arguments[1])

guard let rep = NSBitmapImageRep(
    bitmapDataPlanes: nil,
    pixelsWide: size,
    pixelsHigh: size,
    bitsPerSample: 8,
    samplesPerPixel: 4,
    hasAlpha: true,
    isPlanar: false,
    colorSpaceName: .deviceRGB,
    bytesPerRow: 0,
    bitsPerPixel: 0
) else {
    FileHandle.standardError.write(Data("could not allocate icon bitmap\n".utf8))
    exit(1)
}

NSGraphicsContext.saveGraphicsState()
guard let context = NSGraphicsContext(bitmapImageRep: rep) else { exit(1) }
NSGraphicsContext.current = context

let tile = NSRect(x: 0, y: 0, width: CGFloat(size), height: CGFloat(size))
let background = NSBezierPath(roundedRect: tile.insetBy(dx: 34, dy: 34), xRadius: 220, yRadius: 220)
NSColor(calibratedRed: 0.059, green: 0.051, blue: 0.090, alpha: 1.0).setFill()
background.fill()
NSColor(calibratedRed: 0.141, green: 0.141, blue: 0.196, alpha: 1.0).setStroke()
background.lineWidth = 3
background.stroke()

let center = NSPoint(x: 512, y: 512)
let radius: CGFloat = 286
let violet = NSColor(calibratedRed: 0.655, green: 0.545, blue: 0.980, alpha: 1.0)
let dim = NSColor(calibratedRed: 0.427, green: 0.357, blue: 0.722, alpha: 1.0)

let lines = NSBezierPath()
for index in 0..<6 {
    let angle = -CGFloat.pi / 2 + CGFloat(index) * CGFloat.pi / 3
    let point = NSPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius)
    lines.move(to: center)
    lines.line(to: point)
}
dim.withAlphaComponent(0.82).setStroke()
lines.lineWidth = 9
lines.stroke()

for index in 0..<6 {
    let angle = -CGFloat.pi / 2 + CGFloat(index) * CGFloat.pi / 3
    let point = NSPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius)
    (index % 2 == 0 ? violet : dim).setFill()
    NSBezierPath(ovalIn: NSRect(x: point.x - 33, y: point.y - 33, width: 66, height: 66)).fill()
}

violet.setFill()
NSBezierPath(ovalIn: NSRect(x: center.x - 82, y: center.y - 82, width: 164, height: 164)).fill()
NSColor(calibratedRed: 0.059, green: 0.051, blue: 0.090, alpha: 1.0).setFill()
NSBezierPath(ovalIn: NSRect(x: center.x - 30, y: center.y - 30, width: 60, height: 60)).fill()

NSGraphicsContext.restoreGraphicsState()

guard let data = rep.representation(using: .png, properties: [:]) else {
    FileHandle.standardError.write(Data("could not encode icon\n".utf8))
    exit(1)
}
do {
    try FileManager.default.createDirectory(at: output.deletingLastPathComponent(), withIntermediateDirectories: true)
    try data.write(to: output)
} catch {
    FileHandle.standardError.write(Data("could not write icon: \(error)\n".utf8))
    exit(1)
}
