// Decoder for the binary frame format defined in backend/lifesynth/protocol.py.
//   "LSF1" | uint32 header length | header JSON | 4-byte-aligned sections
const TYPED = { f4: Float32Array, u1: Uint8Array, u2: Uint16Array, u4: Uint32Array, i2: Int16Array }; // i2: preview only
const decoder = new TextDecoder();

export function decodeFrame(buffer) {
  const bytes = new Uint8Array(buffer);
  if (bytes[0] !== 76 || bytes[1] !== 83 || bytes[2] !== 70 || bytes[3] !== 49) {
    throw new Error("not a Lifesynth Cell frame");
  }
  const headerLength = new DataView(buffer).getUint32(4, true);
  const header = JSON.parse(decoder.decode(bytes.subarray(8, 8 + headerLength)));
  const base = 8 + headerLength;
  const sections = {};
  for (const s of header.sections) {
    const T = TYPED[s.dtype];
    sections[s.name] = new T(buffer, base + s.offset, s.nbytes / T.BYTES_PER_ELEMENT);
    sections[s.name].shape = s.shape;
  }
  return { header, ...sections };
}
