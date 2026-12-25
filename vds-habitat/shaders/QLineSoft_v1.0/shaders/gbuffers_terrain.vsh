#version 150 compatibility

out vec2 texcoord;
out vec2 lmcoord;
out vec4 glcolor;
out vec3 viewPos;
out float dist;

uniform float frameTimeCounter;

void main() {
    vec4 pos = gl_Vertex;
    gl_Position = ftransform();
    vec4 vPos = gl_ModelViewMatrix * pos;
    viewPos = vPos.xyz;
    dist = length(viewPos);
    texcoord = (gl_TextureMatrix[0] * gl_MultiTexCoord0).xy;
    lmcoord  = (gl_TextureMatrix[1] * gl_MultiTexCoord1).xy;
    glcolor  = gl_Color;
}
