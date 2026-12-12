/**
 * The generated component catalog (contracts/visual/component-catalog.v1.json), typed
 * for the renderer. The catalog is derived from the Python contracts; the renderer
 * reads its limits instead of keeping its own copy. Pure data: safe to import in tests.
 */
import catalogJson from "../../../contracts/visual/component-catalog.v1.json";
import type { ComponentType } from "../storyboard/components";

type Area = { x: number; y: number; width: number; height: number };

export type CatalogComponent = {
  description: string;
  renderer_status: "primitives_implemented";
  generic_rendering: "implemented";
  renderer_primitives: string[];
  properties: Record<string, unknown>;
  operations: Record<string, string>;
  entrance_operations: string[];
  highlight_target: string | null;
  layout: { min_width_px: number; min_height_px: number; coordinate_space: string; must_fit: string };
  example: Record<string, unknown>;
  limitations: string[];
};

export type ComponentCatalog = {
  catalog: "studioflow.component-catalog.v1";
  catalog_version: string;
  composition_schema: string;
  canvas: { width: number; height: number; fps: number; content_safe_area: Area; caption_reserved_area: Area;
    platform_ui_reserved_bottom_px: number };
  color_roles: Record<string, string>;
  text_styles: Record<"display" | "heading" | "body", number>;
  text_metrics: {
    average_char_em: number; monospace_char_em: number; headline_line_height: number; headline_row_gap_em: number;
    headline_word_gap_em: number; headline_max_lines: number; label_font_px: number; label_padding_px: number;
    label_height_px: number; label_max_width_px: number; mechanical_label_font_px: number; stage_label_font_px: number;
    stage_label_padding_px: number; flow_gap_px: number; flow_min_node_px: { width: number; height: number };
    code_padding_px: { horizontal: number; vertical: number }; code_token_padding_px: number; code_token_gap_em: number;
    code_line_height: number; code_caption_px: number;
    graph_inset_px: { left: number; right: number; top: number; bottom: number };
    axis_label_font_px: number; iso_tilt: number; min_layer_height_px: number;
  };
  easings: string[];
  operations: Record<string, string>;
  components: Record<ComponentType, CatalogComponent>;
};

export const CATALOG = catalogJson as unknown as ComponentCatalog;
