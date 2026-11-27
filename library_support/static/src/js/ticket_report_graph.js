/** @odoo-module */

import { registry } from "@web/core/registry";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { graphView } from "@web/views/graph/graph_view";

class TicketReportGraphRenderer extends GraphRenderer {
    getBarChartData() {
        const data = super.getBarChartData(...arguments);
        for (const dataset of data.datasets) {
            dataset.backgroundColor = "#C8B3E6";
            dataset.hoverBackgroundColor = "#B69BD9";
            dataset.borderColor = "#B69BD9";
            dataset.categoryPercentage = 0.6;
            dataset.barPercentage = 0.6;
            dataset.maxBarThickness = 64;
        }
        return data;
    }
}

registry.category("views").add("library_support_ticket_graph", {
    ...graphView,
    Renderer: TicketReportGraphRenderer,
});
