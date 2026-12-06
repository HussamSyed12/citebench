# Rendering operations guide

If frames stall only when many sprites appear, measure overdraw and batch breaks on a low-end device. Reduce overlapping translucent layers or atlas frequently reused textures before touching resolution.

Export timecodes as rational values tied to the edit timeline frame rate. Rounding milliseconds per caption accumulates drift, especially in fractional frame-rate footage.
