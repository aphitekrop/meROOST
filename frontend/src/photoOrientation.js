// Bake phone JPEG orientation before opening the editor. Preview and upload then
// share the same pixels, instead of asking WebView and Pillow to interpret EXIF twice.
export async function jpegOrientation(file) {
  const buffer = await file.slice(0, 262144).arrayBuffer();
  const data = new DataView(buffer);
  if (data.byteLength < 4 || data.getUint16(0) !== 0xffd8) return 1;
  for (let at = 2; at + 4 <= data.byteLength;) {
    const marker = data.getUint16(at);
    if (marker === 0xffda || marker === 0xffd9) break;
    const size = data.getUint16(at + 2);
    const end = at + size + 2;
    if (size < 2 || end > data.byteLength) break;
    if (marker === 0xffe1 && size >= 16 && data.getUint32(at + 4) === 0x45786966 && data.getUint16(at + 8) === 0) {
      const tiff = at + 10;
      const order = data.getUint16(tiff);
      if (order !== 0x4949 && order !== 0x4d4d) return 1;
      const little = order === 0x4949;
      if (data.getUint16(tiff + 2, little) !== 42) return 1;
      const directory = tiff + data.getUint32(tiff + 4, little);
      if (directory < tiff || directory + 2 > end) return 1;
      const count = data.getUint16(directory, little);
      for (let i = 0; i < count; i++) {
        const entry = directory + 2 + i * 12;
        if (entry + 12 > end) break;
        if (data.getUint16(entry, little) === 0x0112 && data.getUint16(entry + 2, little) === 3 && data.getUint32(entry + 4, little) === 1) {
          const value = data.getUint16(entry + 8, little);
          return value >= 1 && value <= 8 ? value : 1;
        }
      }
    }
    at = end;
  }
  return 1;
}

export async function normalizePhotoForEditor(file) {
  if (typeof createImageBitmap !== 'function') return file;
  let bitmap;
  let canvas;
  try {
    if (await jpegOrientation(file) === 1) return file;
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    if (bitmap.width * bitmap.height > 50_000_000) return file;
    canvas = document.createElement('canvas');
    canvas.width = bitmap.width; canvas.height = bitmap.height;
    canvas.getContext('2d').drawImage(bitmap, 0, 0);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .98));
    return blob ? new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' }) : file;
  } catch {
    // Older WebViews still use the original file and server-side normalization.
    return file;
  } finally {
    bitmap?.close();
    if (canvas) { canvas.width = canvas.height = 1; }
  }
}
