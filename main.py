import asyncio
import json
import os
import platform
import pygame
import random
import sys
import urllib.parse
from functools import lru_cache
from supabase_config import SUPABASE_ANON_KEY, SUPABASE_URL

# Khởi tạo Pygame
pygame.init()
pygame.font.init()

# Cấu hình cửa sổ game
WIDTH, HEIGHT = 520, 620
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("2048")
clock = pygame.time.Clock()
FPS = 120

# Bảng màu (Classic 2048 Palette)
COLOR_BG = (250, 248, 239)
COLOR_GRID = (187, 173, 160)
COLOR_EMPTY_CELL = (205, 193, 180)
COLOR_TEXT_DARK = (119, 110, 101)
COLOR_TEXT_LIGHT = (249, 246, 242)

TILE_COLORS = {
    2: (238, 228, 218),
    4: (237, 224, 200),
    8: (242, 177, 121),
    16: (245, 149, 99),
    32: (246, 124, 95),
    64: (246, 94, 59),
    128: (237, 207, 114),
    256: (237, 204, 97),
    512: (237, 200, 80),
    1024: (237, 197, 63),
    2048: (237, 194, 46),
}

# Cấu hình lưới
GRID_SIZE = 4
TILE_SIZE = 90
GAP = 25
GRID_PADDING = 8
GRID_TOP_OFFSET = 110  # Khoảng trống phía trên cho tiêu đề và điểm số
GRID_BORDER_RADIUS = 20
CELL_BORDER_RADIUS = 12

FONT_PATH = os.path.join(os.path.dirname(__file__), "assets", "NotoSans.ttf")


@lru_cache(maxsize=32)
def load_font(size, bold=False):
    font = pygame.font.Font(FONT_PATH, size)
    font.set_bold(bold)
    return font


@lru_cache(maxsize=128)
def render_tile_text(value, font_size, text_color):
    return load_font(font_size, bold=True).render(str(value), True, text_color)


FONT_TITLE = load_font(46, bold=True)
FONT_SCORE_TITLE = load_font(12, bold=True)
FONT_SCORE_VAL = load_font(20, bold=True)
FONT_GAME_OVER = load_font(40, bold=True)
FONT_INSTRUCTION = load_font(16)
FONT_HINT = load_font(18, bold=True)
FONT_LEADERBOARD = load_font(16)

SUPABASE_FETCH_JS = """
window.Python2048Fetch = function* (method, url, apiKey, body) {
    let result = null;
    const headers = { apikey: apiKey, Accept: "application/json" };
    const options = { method: method, headers: headers };
    if (body) {
        headers["Content-Type"] = "application/json";
        headers["Prefer"] = "return=minimal";
        options.body = body;
    }

    fetch(url, options)
        .then(async response => {
            result = JSON.stringify({
                status: response.status,
                body: await response.text()
            });
        })
        .catch(error => {
            result = JSON.stringify({ status: 0, body: String(error) });
        });

    while (result === null) yield;
    yield encodeURIComponent(result);
}
window.Python2048PromptNickname = function () {
    const savedNickname =
        window.localStorage.getItem("python2048_nickname") ||
        "Ng\\u01b0\\u1eddi ch\\u01a1i";
    const nickname = window.prompt(
        "Nh\\u1eadp nickname hi\\u1ec3n th\\u1ecb tr\\u00ean b\\u1ea3ng x\\u1ebfp h\\u1ea1ng:",
        savedNickname
    );
    return nickname === null ? "" : encodeURIComponent(nickname);
};
window.Python2048GetNickname = function () {
    const nickname = window.localStorage.getItem("python2048_nickname");
    return nickname === null ? "" : encodeURIComponent(nickname);
};
window.Python2048SetNickname = function (encodedNickname) {
    window.localStorage.setItem(
        "python2048_nickname",
        decodeURIComponent(encodedNickname)
    );
};
"""


async def supabase_request(method, url, body=None):
    body_text = json.dumps(body, ensure_ascii=True) if body is not None else ""
    response = await platform.jsiter(
        platform.window.Python2048Fetch(method, url, SUPABASE_ANON_KEY, body_text)
    )
    return json.loads(urllib.parse.unquote(str(response)))


def request_player_nickname():
    saved_nickname = urllib.parse.unquote(
        str(platform.window.Python2048GetNickname() or "")
    )
    entered_nickname = urllib.parse.unquote(
        str(platform.window.Python2048PromptNickname() or "")
    )
    nickname = entered_nickname.strip()[:20] or saved_nickname.strip()[:20] or "Khách"
    platform.window.Python2048SetNickname(urllib.parse.quote(nickname, safe=""))


async def fetch_leaderboard(game):
    if sys.platform not in ("emscripten", "wasi"):
        game.leaderboard_status = "Bảng xếp hạng chỉ dùng trên bản web."
        return
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        game.leaderboard_status = "Chưa cấu hình Supabase."
        return

    game.leaderboard_status = "Đang tải bảng xếp hạng..."
    url = SUPABASE_URL.rstrip("/") + "/rest/v1/leaderboard_scores"
    result = await supabase_request(
        "GET",
        url + "?select=nickname,score&order=score.desc,created_at.asc&limit=10",
    )
    if result["status"] != 200:
        game.leaderboard_status = "Không tải được bảng xếp hạng (HTTP {}).".format(result["status"])
        print("Supabase leaderboard request failed:", result["status"], result["body"])
        return

    game.leaderboard_rows = json.loads(result["body"])
    game.leaderboard_status = ""


async def submit_score_and_load_leaderboard(game):
    if sys.platform not in ("emscripten", "wasi"):
        game.leaderboard_status = "Bảng xếp hạng chỉ dùng trên bản web."
        return
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        game.leaderboard_status = "Chưa cấu hình Supabase."
        return

    encoded_nickname = platform.window.Python2048GetNickname()
    nickname = urllib.parse.unquote(str(encoded_nickname or "")).strip()[:20] or "Khách"

    game.leaderboard_status = "Đang gửi điểm..."
    base_url = SUPABASE_URL.rstrip("/") + "/rest/v1/leaderboard_scores"
    result = await supabase_request(
        "POST",
        base_url,
        {"nickname": nickname, "score": game.score},
    )
    if not 200 <= result["status"] < 300:
        game.leaderboard_status = "Không gửi được điểm (HTTP {}).".format(result["status"])
        print("Supabase submit failed:", result["status"], result["body"])
        return

    await fetch_leaderboard(game)


class Tile:
    """Đại diện cho một ô số có hoạt ảnh trượt và tự thu phóng"""
    def __init__(self, row, col, value):
        self.row = row
        self.col = col
        self.value = value
        
        # Tọa độ pixel hiện tại và mục tiêu
        self.x = self.get_pixel_pos(col)
        self.y = self.get_pixel_pos(row)
        self.start_x = self.x
        self.start_y = self.y
        self.target_x = self.x
        self.target_y = self.y
        self.move_elapsed = 1.0
        self.move_duration = 0.18
        
        # Phục vụ hoạt ảnh
        self.scale = 0.1         # Bắt đầu nhỏ để phóng to khi spawn
        self.is_merging = False  # Đánh dấu đang gộp để tạo hiệu ứng Pulse
        self.pulse_stage = 0     # Giai đoạn phình to
        
    def get_pixel_pos(self, index):
        return GRID_PADDING + index * (TILE_SIZE + GAP) + GAP

    def move_to(self, new_row, new_col):
        self.row = new_row
        self.col = new_col
        self.start_x = self.x
        self.start_y = self.y
        self.target_x = self.get_pixel_pos(new_col)
        self.target_y = self.get_pixel_pos(new_row)
        distance = max(
            abs(self.target_x - self.start_x),
            abs(self.target_y - self.start_y),
        )
        self.move_duration = max(0.07, min(0.16, distance / 1800))
        self.move_elapsed = 0.0

    def update(self, delta_time):
        if self.move_elapsed < 1.0:
            self.move_elapsed = min(1.0, self.move_elapsed + delta_time / self.move_duration)
            progress = self.move_elapsed * self.move_elapsed * (3 - 2 * self.move_elapsed)
            self.x = self.start_x + (self.target_x - self.start_x) * progress
            self.y = self.start_y + (self.target_y - self.start_y) * progress
            if self.move_elapsed == 1.0:
                self.x = self.target_x
                self.y = self.target_y

        # 2. Hiệu ứng phóng to khi xuất hiện (Spawn Pop)
        if self.scale < 1.0 and not self.is_merging:
            self.scale += 0.15
            if self.scale > 1.0:
                self.scale = 1.0

        # 3. Hiệu ứng Pulse (phình ra nhẹ) khi gộp ô
        if self.is_merging:
            if self.pulse_stage == 0:
                self.scale += 0.08
                if self.scale >= 1.2:
                    self.pulse_stage = 1
            elif self.pulse_stage == 1:
                self.scale -= 0.08
                if self.scale <= 1.0:
                    self.scale = 1.0
                    self.is_merging = False
                    self.pulse_stage = 0

    def draw(self, surface):
        color = TILE_COLORS.get(self.value, (60, 58, 50))
        text_color = COLOR_TEXT_DARK if self.value <= 4 else COLOR_TEXT_LIGHT
        
        current_w = int(TILE_SIZE * self.scale)
        current_h = int(TILE_SIZE * self.scale)
        
        center_x = self.x + TILE_SIZE // 2
        center_y = self.y + TILE_SIZE // 2 + GRID_TOP_OFFSET
        
        rect_x = center_x - current_w // 2
        rect_y = center_y - current_h // 2
        
        tile_rect = pygame.Rect(rect_x, rect_y, current_w, current_h)
        pygame.draw.rect(surface, color, tile_rect, border_radius=CELL_BORDER_RADIUS)
        
        # Chỉnh cỡ chữ tự động dựa trên độ dài của số
        font_size = 36 if self.value < 100 else (30 if self.value < 1000 else 22)
        text_surf = render_tile_text(self.value, font_size, text_color)
        text_rect = text_surf.get_rect(center=(center_x, center_y))
        surface.blit(text_surf, text_rect)


class Game2048:
    def __init__(self):
        self.tiles = {}  # {(row, col): Tile_Object}
        self.score = 0
        self.game_over = False
        self.is_animating = False
        self.hint_direction = None
        self.hint_rect = pygame.Rect(0, 0, 0, 0)
        self.nickname_setup_open = False
        self.nickname_start_button_rect = pygame.Rect(
            WIDTH // 2 - 100, HEIGHT // 2 + 52, 200, 54
        )
        self.leaderboard_button_rect = pygame.Rect(170, 30, 175, 55)
        self.leaderboard_panel_rect = pygame.Rect(0, 0, 0, 0)
        self.leaderboard_close_rect = pygame.Rect(0, 0, 0, 0)
        self.leaderboard_open = False
        self.leaderboard_requested = False
        self.leaderboard_status = ""
        self.leaderboard_rows = []
        self.reset_game()

    def reset_game(self):
        self.tiles = {}
        self.score = 0
        self.game_over = False
        self.is_animating = False
        self.hint_direction = None
        self.leaderboard_open = False
        self.leaderboard_requested = False
        self.leaderboard_status = ""
        self.leaderboard_rows = []
        self.spawn_tile()
        self.spawn_tile()

    def spawn_tile(self):
        occupied = self.tiles.keys()
        empty_cells = [(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE) if (r, c) not in occupied]
        
        if empty_cells:
            r, c = random.choice(empty_cells)
            val = 4 if random.random() < 0.1 else 2
            self.tiles[(r, c)] = Tile(r, c, val)

    def draw_background(self):
        screen.fill(COLOR_BG)
        
        # Vẽ Tiêu đề "2048"
        title_surf = FONT_TITLE.render("2048", True, COLOR_TEXT_DARK)
        screen.blit(title_surf, (GRID_PADDING + GAP, 30))

        pygame.draw.rect(screen, COLOR_GRID, self.leaderboard_button_rect, border_radius=12)
        leaderboard_button_surf = FONT_INSTRUCTION.render("Bảng xếp hạng", True, COLOR_TEXT_LIGHT)
        leaderboard_button_rect = leaderboard_button_surf.get_rect(
            center=self.leaderboard_button_rect.center
        )
        screen.blit(leaderboard_button_surf, leaderboard_button_rect)
        
        # Vẽ bảng điểm (Score Box)
        score_box_w = 120
        score_box_h = 55
        score_box_x = WIDTH - GRID_PADDING - GAP - score_box_w
        score_box_y = 30
        
        score_rect = pygame.Rect(score_box_x, score_box_y, score_box_w, score_box_h)
        pygame.draw.rect(screen, COLOR_GRID, score_rect, border_radius=12)
        
        s_title_surf = FONT_SCORE_TITLE.render("SCORE", True, (238, 228, 218))
        s_title_rect = s_title_surf.get_rect(center=(score_box_x + score_box_w // 2, score_box_y + 15))
        screen.blit(s_title_surf, s_title_rect)
        
        s_val_surf = FONT_SCORE_VAL.render(str(self.score), True, (255, 255, 255))
        s_val_rect = s_val_surf.get_rect(center=(score_box_x + score_box_w // 2, score_box_y + 38))
        screen.blit(s_val_surf, s_val_rect)

        # Vẽ Nền lưới chính (Grid Container)
        grid_width = TILE_SIZE * GRID_SIZE + GAP * (GRID_SIZE + 1)
        grid_rect = pygame.Rect(GRID_PADDING, GRID_TOP_OFFSET, grid_width, grid_width)
        pygame.draw.rect(screen, COLOR_GRID, grid_rect, border_radius=GRID_BORDER_RADIUS)
        
        # Vẽ các ô trống nền
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                x = GRID_PADDING + c * (TILE_SIZE + GAP) + GAP
                y = GRID_PADDING + r * (TILE_SIZE + GAP) + GAP + GRID_TOP_OFFSET
                pygame.draw.rect(
                    screen,
                    COLOR_EMPTY_CELL,
                    (x, y, TILE_SIZE, TILE_SIZE),
                    border_radius=CELL_BORDER_RADIUS,
                )

    def move(self, direction):
        if self.game_over or self.is_animating:
            return

        if direction in ("LEFT", "UP"):
            indices = list(range(GRID_SIZE))
        else:
            indices = list(range(GRID_SIZE - 1, -1, -1))

        moved = False
        merged_positions = set()
        new_tiles = {}

        def get_next_pos(r, c, dr, dc):
            curr_r, curr_col = r, c
            while True:
                next_r, next_col = curr_r + dr, curr_col + dc
                if not (0 <= next_r < GRID_SIZE and 0 <= next_col < GRID_SIZE):
                    break
                if (next_r, next_col) in self.tiles or (next_r, next_col) in new_tiles:
                    break
                curr_r, curr_col = next_r, next_col
            return curr_r, curr_col

        # Hướng di chuyển
        dr, dc = 0, 0
        if direction == "UP": dr = -1
        elif direction == "DOWN": dr = 1
        elif direction == "LEFT": dc = -1
        elif direction == "RIGHT": dc = 1

        for r in (indices if dr != 0 else range(GRID_SIZE)):
            for c in (indices if dc != 0 else range(GRID_SIZE)):
                if (r, c) in self.tiles:
                    tile = self.tiles[(r, c)]
                    next_r, next_c = get_next_pos(r, c, dr, dc)
                    
                    target_r, target_c = next_r + dr, next_c + dc
                    can_merge = False
                    
                    if 0 <= target_r < GRID_SIZE and 0 <= target_c < GRID_SIZE:
                        other_tile = self.tiles.get((target_r, target_c)) or new_tiles.get((target_r, target_c))
                        if other_tile and other_tile.value == tile.value and (target_r, target_c) not in merged_positions:
                            can_merge = True

                    if can_merge:
                        tile.move_to(target_r, target_c)
                        merged_tile = Tile(target_r, target_c, tile.value * 2)
                        merged_tile.is_merging = True
                        merged_tile.scale = 1.0
                        
                        new_tiles[(target_r, target_c)] = merged_tile
                        merged_positions.add((target_r, target_c))
                        self.score += tile.value * 2
                        moved = True
                    else:
                        if (next_r, next_c) != (r, c):
                            tile.move_to(next_r, next_c)
                            moved = True
                        new_tiles[(next_r, next_c)] = tile

        if moved:
            self.tiles = new_tiles
            self.is_animating = True
        else:
            if len(self.tiles) == GRID_SIZE * GRID_SIZE and not self.can_move():
                self.game_over = True

    def can_move(self):
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                tile = self.tiles.get((r, c))
                if not tile:
                    return True
                val = tile.value
                for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
                        adj_tile = self.tiles.get((nr, nc))
                        if adj_tile and adj_tile.value == val:
                            return True
        return False

    def get_hint(self):
        """Du doan nuoc di tot nhat bang cach mo phong va danh gia bang."""
        if self.game_over or self.is_animating:
            return

        grid = [[0] * GRID_SIZE for _ in range(GRID_SIZE)]
        for (r, c), tile in self.tiles.items():
            grid[r][c] = tile.value

        best_direction = None
        best_score = float("-inf")
        direction_names = ("UP", "DOWN", "LEFT", "RIGHT")

        for direction in direction_names:
            moved, merge_score, next_grid = self.simulate_move(grid, direction)
            if not moved:
                continue

            # Xem truoc mot luot sinh ô ngau nhien: uu tien ô trong va bang on dinh.
            empty_cells = [
                (r, c)
                for r in range(GRID_SIZE)
                for c in range(GRID_SIZE)
                if next_grid[r][c] == 0
            ]
            if empty_cells:
                spawn_score = 0
                for r, c in empty_cells:
                    grid_2 = [row[:] for row in next_grid]
                    grid_4 = [row[:] for row in next_grid]
                    grid_2[r][c] = 2
                    grid_4[r][c] = 4
                    spawn_score += 0.9 * self.evaluate_grid(grid_2)
                    spawn_score += 0.1 * self.evaluate_grid(grid_4)
                spawn_score /= len(empty_cells)
                position_score = spawn_score
            else:
                position_score = self.evaluate_grid(next_grid)

            total_score = merge_score * 2.0 + position_score
            if total_score > best_score:
                best_score = total_score
                best_direction = direction

        self.hint_direction = best_direction

    def simulate_move(self, grid, direction):
        next_grid = [row[:] for row in grid]
        moved = False
        merge_score = 0

        if direction in ("LEFT", "RIGHT"):
            lines = [[next_grid[r][c] for c in range(GRID_SIZE)] for r in range(GRID_SIZE)]
            reverse = direction == "RIGHT"
        else:
            lines = [[next_grid[r][c] for r in range(GRID_SIZE)] for c in range(GRID_SIZE)]
            reverse = direction == "DOWN"

        for line_index, original_line in enumerate(lines):
            line = list(reversed(original_line)) if reverse else list(original_line)
            compact = [value for value in line if value != 0]
            merged = []
            i = 0
            while i < len(compact):
                if i + 1 < len(compact) and compact[i] == compact[i + 1]:
                    value = compact[i] * 2
                    merged.append(value)
                    merge_score += value
                    i += 2
                else:
                    merged.append(compact[i])
                    i += 1

            merged.extend([0] * (GRID_SIZE - len(merged)))
            if reverse:
                merged = list(reversed(merged))

            if direction in ("LEFT", "RIGHT"):
                for c in range(GRID_SIZE):
                    if next_grid[line_index][c] != merged[c]:
                        moved = True
                    next_grid[line_index][c] = merged[c]
            else:
                for r in range(GRID_SIZE):
                    if next_grid[r][line_index] != merged[r]:
                        moved = True
                    next_grid[r][line_index] = merged[r]

        return moved, merge_score, next_grid

    def evaluate_grid(self, grid):
        import math

        empty_count = sum(1 for r in range(GRID_SIZE) for c in range(GRID_SIZE) if grid[r][c] == 0)
        score = empty_count * 180

        values = [grid[r][c] for r in range(GRID_SIZE) for c in range(GRID_SIZE)]
        max_value = max(values)
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                if grid[r][c] == max_value:
                    distance = abs(r - 0) + abs(c - 0)
                    score -= distance * 260

        smoothness = 0
        monotonicity = 0
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                if grid[r][c] == 0:
                    continue
                value = math.log2(grid[r][c])
                if c + 1 < GRID_SIZE and grid[r][c + 1]:
                    smoothness -= abs(value - math.log2(grid[r][c + 1])) * 12
                if r + 1 < GRID_SIZE and grid[r + 1][c]:
                    smoothness -= abs(value - math.log2(grid[r + 1][c])) * 12

        # Khuyen khich cac hang va cot giam dan ve mot goc tren-trai.
        for r in range(GRID_SIZE):
            row_values = [math.log2(v) if v else 0 for v in grid[r]]
            for c in range(GRID_SIZE - 1):
                if row_values[c] >= row_values[c + 1]:
                    monotonicity += row_values[c] - row_values[c + 1]

        for c in range(GRID_SIZE):
            col_values = [math.log2(grid[r][c]) if grid[r][c] else 0 for r in range(GRID_SIZE)]
            for r in range(GRID_SIZE - 1):
                if col_values[r] >= col_values[r + 1]:
                    monotonicity += col_values[r] - col_values[r + 1]

        score += smoothness
        score += monotonicity * 8
        score += max_value * 2
        return score

    def update(self, delta_time):
        animating = False
        for tile in list(self.tiles.values()):
            tile.update(delta_time)
            if tile.x != tile.target_x or tile.y != tile.target_y or tile.is_merging:
                animating = True

        if self.is_animating and not animating:
            self.is_animating = False
            self.spawn_tile()
            self.hint_direction = None
            if len(self.tiles) == GRID_SIZE * GRID_SIZE and not self.can_move():
                self.game_over = True

    def draw(self):
        self.draw_background()
        
        # Vẽ các ô số
        for tile in self.tiles.values():
            tile.draw(screen)

        hint_text = "Chạm vào đây/H: Hiện gợi ý"
        if self.hint_direction:
            arrows = {"UP": "Lên", "DOWN": "Xuống", "LEFT": "Trái", "RIGHT": "Phải"}
            hint_text = "Gợi ý: di chuyển " + arrows[self.hint_direction]

        hint_surf = FONT_HINT.render(hint_text, True, COLOR_TEXT_DARK)
        self.hint_rect = hint_surf.get_rect(center=(WIDTH // 2, HEIGHT - 36))
        screen.blit(hint_surf, self.hint_rect)

        # Trạng thái Game Over (Phủ màn mờ)
        if self.game_over:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((250, 248, 239, 220))  # Trắng sữa trong suốt nhẹ
            screen.blit(overlay, (0, 0))

            over_surf = FONT_GAME_OVER.render("Game Over!", True, COLOR_TEXT_DARK)
            over_rect = over_surf.get_rect(center=(WIDTH // 2, 55))
            screen.blit(over_surf, over_rect)

            score_surf = FONT_SCORE_VAL.render("Điểm của bạn: {}".format(self.score), True, COLOR_TEXT_DARK)
            score_rect = score_surf.get_rect(center=(WIDTH // 2, 95))
            screen.blit(score_surf, score_rect)

            title_surf = FONT_SCORE_VAL.render("BẢNG XẾP HẠNG TOP 10", True, COLOR_TEXT_DARK)
            title_rect = title_surf.get_rect(center=(WIDTH // 2, 140))
            screen.blit(title_surf, title_rect)

            if self.leaderboard_status:
                status_surf = FONT_INSTRUCTION.render(self.leaderboard_status, True, COLOR_TEXT_DARK)
                status_rect = status_surf.get_rect(center=(WIDTH // 2, 180))
                screen.blit(status_surf, status_rect)
            else:
                for rank, entry in enumerate(self.leaderboard_rows[:10], start=1):
                    nickname = str(entry.get("nickname", "Khách"))[:20]
                    score = entry.get("score", 0)
                    row_text = "{}. {:<20} {}".format(rank, nickname, score)
                    row_surf = FONT_LEADERBOARD.render(row_text, True, COLOR_TEXT_DARK)
                    screen.blit(row_surf, (55, 170 + (rank - 1) * 28))

            ins_surf = FONT_INSTRUCTION.render("Chạm hoặc nhấn R để chơi lại", True, COLOR_TEXT_DARK)
            ins_rect = ins_surf.get_rect(center=(WIDTH // 2, HEIGHT - 22))
            screen.blit(ins_surf, ins_rect)

        if self.nickname_setup_open:
            self.draw_nickname_setup()
        elif self.leaderboard_open:
            self.draw_leaderboard_overlay()

    def draw_nickname_setup(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((40, 38, 34, 190))
        screen.blit(overlay, (0, 0))

        panel_rect = pygame.Rect(36, 170, WIDTH - 72, 280)
        pygame.draw.rect(screen, COLOR_BG, panel_rect, border_radius=8)

        title_surf = FONT_SCORE_VAL.render("Chào mừng đến 2048!", True, COLOR_TEXT_DARK)
        title_rect = title_surf.get_rect(center=(WIDTH // 2, panel_rect.top + 52))
        screen.blit(title_surf, title_rect)

        message_surf = FONT_INSTRUCTION.render(
            "Nhập nickname để lưu điểm trên", True, COLOR_TEXT_DARK
        )
        message_rect = message_surf.get_rect(center=(WIDTH // 2, panel_rect.top + 112))
        screen.blit(message_surf, message_rect)

        message_surf = FONT_INSTRUCTION.render(
            "bảng xếp hạng chung.", True, COLOR_TEXT_DARK
        )
        message_rect = message_surf.get_rect(center=(WIDTH // 2, panel_rect.top + 140))
        screen.blit(message_surf, message_rect)

        pygame.draw.rect(
            screen, COLOR_GRID, self.nickname_start_button_rect, border_radius=6
        )
        button_surf = FONT_INSTRUCTION.render("Bắt đầu", True, COLOR_TEXT_LIGHT)
        screen.blit(
            button_surf,
            button_surf.get_rect(center=self.nickname_start_button_rect.center),
        )

        instruction_surf = FONT_INSTRUCTION.render(
            "Chạm nút để nhập tên", True, COLOR_TEXT_DARK
        )
        instruction_rect = instruction_surf.get_rect(
            center=(WIDTH // 2, panel_rect.bottom - 20)
        )
        screen.blit(instruction_surf, instruction_rect)

    def draw_leaderboard_overlay(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((40, 38, 34, 190))
        screen.blit(overlay, (0, 0))

        self.leaderboard_panel_rect = pygame.Rect(24, 56, WIDTH - 48, HEIGHT - 112)
        pygame.draw.rect(screen, COLOR_BG, self.leaderboard_panel_rect, border_radius=8)

        title_surf = FONT_SCORE_VAL.render("BẢNG XẾP HẠNG TOP 10", True, COLOR_TEXT_DARK)
        title_rect = title_surf.get_rect(
            center=(WIDTH // 2, self.leaderboard_panel_rect.top + 38)
        )
        screen.blit(title_surf, title_rect)

        self.leaderboard_close_rect = pygame.Rect(
            self.leaderboard_panel_rect.right - 45,
            self.leaderboard_panel_rect.top + 12,
            32,
            32,
        )
        pygame.draw.rect(screen, COLOR_GRID, self.leaderboard_close_rect, border_radius=5)
        close_surf = FONT_INSTRUCTION.render("X", True, COLOR_TEXT_LIGHT)
        screen.blit(close_surf, close_surf.get_rect(center=self.leaderboard_close_rect.center))

        if self.leaderboard_status:
            status_surf = FONT_INSTRUCTION.render(self.leaderboard_status, True, COLOR_TEXT_DARK)
            status_rect = status_surf.get_rect(
                center=(WIDTH // 2, self.leaderboard_panel_rect.top + 100)
            )
            screen.blit(status_surf, status_rect)
        elif not self.leaderboard_rows:
            empty_surf = FONT_INSTRUCTION.render("Chưa có điểm nào được ghi nhận.", True, COLOR_TEXT_DARK)
            empty_rect = empty_surf.get_rect(
                center=(WIDTH // 2, self.leaderboard_panel_rect.top + 100)
            )
            screen.blit(empty_surf, empty_rect)
        else:
            for rank, entry in enumerate(self.leaderboard_rows[:10], start=1):
                nickname = str(entry.get("nickname", "Khách"))[:20]
                score = str(entry.get("score", 0))
                row_y = self.leaderboard_panel_rect.top + 88 + (rank - 1) * 30

                name_surf = FONT_LEADERBOARD.render(
                    "{}. {}".format(rank, nickname), True, COLOR_TEXT_DARK
                )
                screen.blit(name_surf, (self.leaderboard_panel_rect.left + 28, row_y))

                score_surf = FONT_LEADERBOARD.render(score, True, COLOR_TEXT_DARK)
                score_rect = score_surf.get_rect(
                    midright=(self.leaderboard_panel_rect.right - 28, row_y + 12)
                )
                screen.blit(score_surf, score_rect)

        instruction_surf = FONT_INSTRUCTION.render(
            "Chạm X hoặc bên ngoài bảng để đóng", True, COLOR_TEXT_DARK
        )
        instruction_rect = instruction_surf.get_rect(
            center=(WIDTH // 2, self.leaderboard_panel_rect.bottom - 24)
        )
        screen.blit(instruction_surf, instruction_rect)


async def main():
    game = Game2048()
    running = True
    pointer_start = None
    if sys.platform in ("emscripten", "wasi"):
        platform.window.eval(SUPABASE_FETCH_JS)
        if SUPABASE_URL and SUPABASE_ANON_KEY:
            game.nickname_setup_open = True

    def open_leaderboard():
        game.leaderboard_open = True
        asyncio.create_task(fetch_leaderboard(game))

    def begin_game():
        request_player_nickname()
        game.nickname_setup_open = False

    def finish_pointer(pos):
        nonlocal pointer_start
        if pointer_start is None:
            return

        start = pointer_start
        pointer_start = None
        dx = pos[0] - start[0]
        dy = pos[1] - start[1]

        if game.nickname_setup_open:
            if (
                max(abs(dx), abs(dy)) < 35
                and game.nickname_start_button_rect.collidepoint(pos)
            ):
                begin_game()
            return

        if game.leaderboard_open:
            if (
                game.leaderboard_close_rect.collidepoint(pos)
                or not game.leaderboard_panel_rect.collidepoint(pos)
            ):
                game.leaderboard_open = False
            return

        if max(abs(dx), abs(dy)) < 35:
            if game.leaderboard_button_rect.collidepoint(pos):
                open_leaderboard()
                return
            if game.game_over:
                game.reset_game()
            elif game.hint_rect.inflate(24, 16).collidepoint(pos):
                game.get_hint()
            return

        if game.game_over:
            return

        if abs(dx) > abs(dy):
            game.move("RIGHT" if dx > 0 else "LEFT")
        else:
            game.move("DOWN" if dy > 0 else "UP")

    while running:
        delta_time = clock.tick(FPS) / 1000.0
        
        # Xử lý các sự kiện bàn phím/chuột
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                pointer_start = event.pos
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                finish_pointer(event.pos)
            elif event.type == pygame.FINGERDOWN:
                pointer_start = (int(event.x * WIDTH), int(event.y * HEIGHT))
            elif event.type == pygame.FINGERUP:
                finish_pointer((int(event.x * WIDTH), int(event.y * HEIGHT)))
            elif event.type == pygame.KEYDOWN:
                if game.nickname_setup_open:
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        begin_game()
                elif event.key == pygame.K_l and not game.leaderboard_open:
                    open_leaderboard()
                elif game.leaderboard_open:
                    if event.key in (pygame.K_ESCAPE, pygame.K_l):
                        game.leaderboard_open = False
                elif game.game_over:
                    if event.key == pygame.K_r:
                        game.reset_game()
                else:
                    if event.key == pygame.K_LEFT or event.key == pygame.K_a:
                        game.move("LEFT")
                    elif event.key == pygame.K_RIGHT or event.key == pygame.K_d:
                        game.move("RIGHT")
                    elif event.key == pygame.K_UP or event.key == pygame.K_w:
                        game.move("UP")
                    elif event.key == pygame.K_DOWN or event.key == pygame.K_s:
                        game.move("DOWN")
                    elif event.key == pygame.K_h:
                        game.get_hint()

        # Cập nhật logic di chuyển / hoạt ảnh
        game.update(delta_time)
        if game.game_over and not game.leaderboard_requested:
            game.leaderboard_requested = True
            game.leaderboard_status = "Đang tải bảng xếp hạng..."
            asyncio.create_task(submit_score_and_load_leaderboard(game))
        
        # Render hình ảnh ra màn hình
        game.draw()
        pygame.display.flip()
        await asyncio.sleep(0)


if __name__ == "__main__":
    asyncio.run(main())
