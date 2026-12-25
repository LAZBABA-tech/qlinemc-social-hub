#version 150 compatibility

uniform sampler2D gtexture;
uniform sampler2D lightmap;
uniform vec3 fogColor;
uniform float far;

in vec2 texcoord;
in vec2 lmcoord;
in vec4 glcolor;
in float dist;

/* DRAWBUFFERS:0 */
layout(location = 0) out vec4 fragColor;

void main() {
    vec4 albedo = texture(gtexture, texcoord) * glcolor;
    if (albedo.a < 0.1) discard;

    vec3 lm = texture(lightmap, lmcoord).rgb;

    // QLineSoft sicak gun isigi + zumrut golge tonu
    vec3 warmSun = vec3(1.06, 1.02, 0.94);
    vec3 coolShadow = vec3(0.84, 0.96, 0.94);
    float sunFactor = clamp(lmcoord.y * 1.15, 0.0, 1.0);
    vec3 tint = mix(coolShadow, warmSun, sunFactor);

    // Mesale / lav / fener sicak parlama (blocklight)
    float blockGlow = pow(clamp(lmcoord.x, 0.0, 1.0), 1.8);
    vec3 emissive = vec3(1.18, 0.88, 0.48) * blockGlow * 0.32;

    vec3 color = albedo.rgb * lm * tint + albedo.rgb * emissive;

    // Yumusak atmosferik derinlik sisi (soft aerial haze)
    float fogFactor = clamp((dist - far * 0.35) / max(16.0, far * 0.65), 0.0, 0.72);
    vec3 softHorizon = mix(fogColor, vec3(0.62, 0.88, 0.82), 0.28);
    color = mix(color, softHorizon, fogFactor * fogFactor);

    fragColor = vec4(color, albedo.a);
}
