with open('/tmp/rwide/rwide/static/app.js', 'r') as f:
    lines = f.readlines()

# Insert after line 401 (index 400), which is the pxNew line
new_lines = lines[:401] + [
    'on("pxTool", async e => {\n',
    '  const tool = $("pxTool").value;\n',
    '  if (tool === "bg-remover") {\n',
    '    const img = ctx.getImageData(0, 0, canvas.width, canvas.height);\n',
    '    const data = img.data;\n',
    '    for (let i = 0; i < data.length; i += 4) {\n',
    '      const alpha = data[i + 3];\n',
    '      if (alpha < 128) {\n',
    '        data[i] = 0;      // R\n',
    '        data[i + 1] = 0;  // G\n',
    '        data[i + 2] = 0;  // B\n',
    '        data[i + 3] = 0;  // A - make transparent black\n',
    '      }\n',
    '    }\n',
    '    ctx.putImageData(img, 0, 0);\n',
    '  }\n',
    '});\n',
    '\n'
]
with open('/tmp/rwide/rwide/static/app.js', 'w') as f:
    f.writelines(new_lines)
print('Done - app.js patched')