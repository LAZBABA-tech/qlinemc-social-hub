#version 150 compatibility

uniform sampler2D colortex0;
uniform float viewWidth;
uniform float viewHeight;

in vec2 texcoord;

/* DRAWBUFFERS:0 */
layout(location = 0) out vec4 fragColor;

// QLineSoft Ayar Sabitleri (Yonetim panelinden canli guncellenebilir)
#define QLINE_WARMTH 1.03
#define QLINE_BLOOM 0.12
#define QLINE_SATURATION 1.14
#define QLINE_VIGNETTE 0.20

vec3 acesFilm(vec3 x) {
    float a = 2.51;
    float b = 0.03;
    float c = 2.43;
    float d = 0.59;
    float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec3 base = texture(colortex0, texcoord).rgb;

    // Ultra hafif 5-tap soft bloom (VDS CPU dostu)
    vec2 px = vec2(2.2 / max(1.0, viewWidth), 2.2 / max(1.0, viewHeight));
    vec3 blur = (
        texture(colortex0, texcoord + vec2( px.x,  px.y)).rgb +
        texture(colortex0, texcoord + vec2(-px.x,  px.y)).rgb +
        texture(colortex0, texcoord + vec2( px.x, -px.y)).rgb +
        texture(colortex0, texcoord + vec2(-px.x, -px.y)).rgb
    ) * 0.25;
    vec3 bright = max(blur - vec3(0.68), vec3(0.0));
    vec3 color = base + bright * QLINE_BLOOM * 1.45;

    // QLineMC imza altin-zumrut renk grading
    color.r *= QLINE_WARMTH;
    color.g *= 1.02;
    color.b *= (2.0 - QLINE_WARMTH) * 0.99;

    // Canli ama goz yormayan soft doygunluk
    float luma = dot(color, vec3(0.2126, 0.7152, 0.0722));
    color = mix(vec3(luma), color, QLINE_SATURATION);

    // ACES sinematik ton haritalama
    color = acesFilm(color * 1.12);

    // Yumusak sinematik kenar karartmasi (vignette)
    vec2 centered = texcoord - vec2(0.5);
    float vig = 1.0 - dot(centered, centered) * QLINE_VIGNETTE * 2.2;
    color *= clamp(vig, 0.72, 1.0);

    fragColor = vec4(color, 1.0);
}
