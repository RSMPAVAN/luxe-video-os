// swift cutout.swift in.png out_mask.png : the foreground subjects as a white-on-black mask (macOS Vision, on this Mac, free)
import Vision
import CoreImage
let a = CommandLine.arguments
let h = VNImageRequestHandler(url: URL(fileURLWithPath: a[1]))
let r = VNGenerateForegroundInstanceMaskRequest()
try h.perform([r])
guard let o = r.results?.first else { print("no subject found"); exit(4) }
let m = CIImage(cvPixelBuffer: try o.generateScaledMaskForImage(forInstances: o.allInstances, from: h))
try CIContext().writePNGRepresentation(of: m, to: URL(fileURLWithPath: a[2]), format: .L8, colorSpace: CGColorSpace(name: CGColorSpace.linearGray)!)
print("subjects", o.allInstances.count)
