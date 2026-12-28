<script setup lang="ts">
import { onMounted, ref } from "vue";
const art = ref<HTMLCanvasElement>();
onMounted(() => {
  const c = art.value!.getContext("2d")!;
  let seed = 273;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  function box(
    x: number,
    y: number,
    w: number,
    h: number,
    color: string | CanvasGradient,
  ) {
    c.fillStyle = color;
    c.fillRect(Math.floor(x), Math.floor(y), Math.ceil(w), Math.ceil(h));
  }
  function circle(x: number, y: number, r: number, color: string) {
    for (let j = -r; j <= r; j++) {
      const dx = Math.round(Math.sqrt(r * r - j * j));
      box(x - dx, y + j, dx * 2 + 1, 1, color);
    }
  }
  const sky = c.createLinearGradient(0, 0, 0, 60);
  ["#102937", "#205359", "#4f9691", "#a0c6a0", "#ffc77a", "#e99c68"].forEach(
    (s, i) => sky.addColorStop(i / 5, s),
  );
  box(0, 0, 440, 100, sky);
  const glow = c.createRadialGradient(291, 40, 5, 291, 40, 76);
  glow.addColorStop(0, "#ffe197");
  glow.addColorStop(0.4, "#ffd38487");
  glow.addColorStop(1, "#ffd08700");
  box(190, 0, 200, 75, glow);
  for (let i = 0; i < 110; i++)
    box(145 + random() * 280, random() * 31, 1, 1, "#e3fff97c");
  for (const [x, y] of [
    [236, 16],
    [328, 11],
    [399, 20],
    [190, 21],
    [266, 8],
  ]) {
    box(x - 1, y, 3, 1, "#eaffea");
    box(x, y - 1, 1, 3, "#eaffea");
  }
  circle(291, 40, 15, "#ffcf80");
  circle(291, 40, 14, "#fff4b7");
  for (let i = 0; i < 32; i++) {
    const x = 148 + random() * 282,
      y = 12 + random() * 34;
    for (let n = 0; n < 6; n++)
      box(
        x + random() * 18,
        y + random() * 3,
        4 + random() * 15,
        1,
        y > 30 ? "#ffe59977" : "#afddd332",
      );
  }
  for (let i = 0; i < 6; i++) {
    const x = Math.round(250 + random() * 24),
      y = Math.round(18 + random() * 12);
    box(x - 1, y, 1, 1, "#204047");
    box(x, y + 1, 1, 1, "#204047");
    box(x + 1, y, 1, 1, "#204047");
  }
  function pine(x: number, b: number, h: number, col: string, rim: string) {
    box(x, b - h, 1, h, col);
    for (let y = 2; y < h - 1; y++) {
      const w = Math.floor(
        y * 0.23 * (0.68 + random() * 0.51) * (1 - (y % 5 === 0 ? 0.38 : 0)),
      );
      box(x - w, b - h + y, w * 2 + 1, 1, col);
      if (random() > 0.52) box(x - w, b - h + y, Math.max(1, w * 0.28), 1, rim);
    }
  }
  function ridge(points: number[], col: string, rim: string, trees = 0) {
    for (let x = 0; x < 440; x++) {
      const t = (x / 440) * (points.length - 1),
        i = Math.floor(t);
      const y = Math.floor(
        points[i] +
          (points[i + 1] - points[i]) * (t - i) +
          Math.sin(x * 0.42) * 1.2 +
          random() * 2,
      );
      box(x, y, 1, 100 - y, col);
      if (points[i + 1] > points[i]) box(x, y, 1, 1 + random() * 3, rim);
      if (trees && random() < 0.55)
        pine(x, y + 3, Math.floor(4 + trees * random()), col, rim);
    }
  }
  ridge([39, 31, 30, 38, 21, 43, 29, 53, 36, 25, 40, 29], "#648e81", "#b6b680");
  ridge([44, 45, 40, 38, 32, 52, 44, 55, 50, 30, 54, 39], "#337975", "#609786");
  ridge(
    [53, 44, 43, 35, 46, 48, 57, 61, 52, 47, 39, 36],
    "#1c5a5b",
    "#32726a",
    6,
  );
  // Light on the water between the ridgelines.
  for (let y = 59; y < 100; y++) {
    box(0, y, 440, 1, y < 64 ? "#6da296" : y < 78 ? "#468d83" : "#256967");
    for (let j = 0; j < 40; j++) {
      const x = 170 + random() * 220;
      box(
        x,
        y,
        1 + random() * 7,
        1,
        Math.abs(x - 290) < (y - 53) * 0.65
          ? "#ffde93aa"
          : random() > 0.5
            ? "#b5d29c66"
            : "#12505a76",
      );
    }
  }
  ridge(
    [43, 48, 47, 54, 54, 64, 73, 120, 64, 57, 59, 55],
    "#104446",
    "#1c6357",
    10,
  );
  ridge(
    [74, 60, 54, 66, 62, 76, 87, 122, 82, 67, 65, 52],
    "#092e32",
    "#105042",
    14,
  );
  for (const [x, b, h] of [
    [191, 86, 52],
    [213, 82, 44],
    [207, 85, 63],
    [226, 88, 38],
    [236, 90, 27],
    [408, 80, 62],
    [422, 81, 75],
    [397, 82, 48],
    [436, 76, 70],
    [321, 97, 23],
    [244, 96, 21],
  ]) {
    pine(x, b, h, "#082629", "#154739");
  }
  // Grass, rock strata and vines on the lookout.
  for (let x = 305; x < 440; x++) {
    const y = Math.floor(
      76 + Math.sin(x / 12) * 2 + random() * 2 - (x - 310) / 13,
    );
    box(x, y, 1, 101 - y, "#08191e");
    box(x, y - 2, 1, 3 + random() * 5, "#165540");
    box(x, y - 3, 1, 1 + random() * 3, "#33945d");
    box(x, y - 3, 1, 1, random() > 0.4 ? "#77c869" : "#57b577");
    if (random() > 0.68) box(x, y - 4 - random() * 3, 1, 3, "#7ac761");
    if (random() > 0.7) box(x, y + 3, 1, 2 + random() * 10, "#124439");
    if (random() > 0.84) box(x, y - 6, 1, 1, "#ffcf70");
  }
  for (let i = 0; i < 90; i++)
    box(
      306 + random() * 130,
      82 + random() * 16,
      random() * 5 + 1,
      1,
      "#163532",
    );
  // A little field robot. Each entry is a hand-placed pixel.
  const colors: Record<string, string> = {
    k: "#091d27",
    s: "#417173",
    v: "#83aba0",
    w: "#d5edcb",
    h: "#fff9da",
    a: "#4bf4b1",
    b: "#21987d",
    p: "#ffb767",
    f: "#152d36",
  };
  const robot = [
    "                  aaa     ",
    "                 ahhaa    ",
    "                  aba     ",
    "                  kk      ",
    "                 kk       ",
    "     kkkkkkkkkkkkks       ",
    "   kkhhhhhhhhhhhhwwkk     ",
    "  khhhhhwwwwwwwwwwwwvk    ",
    " khwwwwwwwwwwwwwwwwwvvk   ",
    " khwkkkkkkkkkkkkwwwwvvk   ",
    " kwkffffffffffffkwvvvsskk ",
    " khkfffaaffffaafkwvvksvvk ",
    " kwkfffaaffffaafkwvvkswsk ",
    " kwkfffaaffffaafkwvvksvvk ",
    " kwkffffffffffffkwvvksskk ",
    " kvwkkkkkkkkkkkkwvvvssk   ",
    "  kvwwwwwwwwwwwvvvvssk    ",
    "   kksssssssssssssskk     ",
    "     kkkkfffffkkkkk       ",
    "    kppppppppppppppk      ",
    "    kkkpppppppppkkkpppk   ",
    "    khwkkwwwwwwkvvskkpppk ",
    "   khwskvwwabwwkhwvk  kppk",
    "   kwvskvwvaavvkwvsk   kkk",
    "  kksskkvvvvvvvksssk      ",
    " khwwwwkskkkkkkkffkk      ",
    " khwvvvkffkhwwwvkkk       ",
    " kwvssskfkhwwwvvsk        ",
    "  kkkkkkkkwvvsssk         ",
    "          kkkkkk          ",
  ];
  robot.forEach((line, j) =>
    [...line].forEach((s, i) => {
      if (colors[s]) box(337 + i * 1.5, 29 + j * 1.5, 1.5, 1.5, colors[s]);
    }),
  );
  for (let i = 0; i < 35; i++)
    box(114 + random() * 320, 46 + random() * 48, 1, 1, "#d1fe7ea8");
});
</script>
<template>
  <div class="landscape" aria-hidden="true">
    <canvas ref="art" width="440" height="100"></canvas
    ><i
      v-for="n in 8"
      :key="n"
      :style="{
        right: n * 5.7 + '%',
        top: 25 + ((n * 19) % 65) + '%',
        animationDelay: n * -0.57 + 's',
      }"
    />
  </div>
</template>
