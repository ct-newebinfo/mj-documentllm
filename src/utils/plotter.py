import pandas as pd
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
import numpy as np

# Set Chinese font for Matplotlib
plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'Microsoft JhengHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

# Available color schemes for Plotly
COLOR_SCHEMES = {
    "預設 (Plotly)": None,
    "藍橘漸層 (Safe)": px.colors.qualitative.Safe,
    "柔和色調 (Pastel)": px.colors.qualitative.Pastel,
    "鮮豔活力 (Vivid)": px.colors.qualitative.Vivid,
    "暗色主題 (Dark24)": px.colors.qualitative.Dark24,
    "明亮主題 (Light24)": px.colors.qualitative.Light24,
    "彩虹色 (Plotly)": px.colors.qualitative.Plotly,
    "復古風 (Antique)": px.colors.qualitative.Antique,
    "粉彩系 (Pastel1)": px.colors.qualitative.Pastel1,
    "商業簡約 (Set2)": px.colors.qualitative.Set2,
    "高對比 (Bold)": px.colors.qualitative.Bold,
}

# Continuous color scales for heatmaps
CONTINUOUS_SCALES = {
    "藍白紅 (RdBu)": "RdBu",
    "藍色系 (Blues)": "Blues",
    "綠色系 (Greens)": "Greens",
    "橘色系 (Oranges)": "Oranges",
    "紫色系 (Purples)": "Purples",
    "熱力圖 (Hot)": "Hot",
    "冷色系 (Ice)": "ice",
    "彩虹 (Rainbow)": "rainbow",
    "專業深色 (Viridis)": "Viridis",
    "日落色 (Sunset)": "Sunset",
}

class ChartPlotter:
    @staticmethod
    def plot_bar_mpl(df: pd.DataFrame, x_col: str, y_cols: list, title: str = None):
        """Matplotlib Bar Chart"""
        fig, ax = plt.subplots(figsize=(10, 6))
        
        # Simple bar if 1 y_col, grouped if multiple
        if len(y_cols) == 1:
            y_col = y_cols[0]
            ax.bar(df[x_col], df[y_col], color='skyblue')
            ax.set_ylabel(y_col)
        else:
            x = np.arange(len(df))
            width = 0.8 / len(y_cols)
            for i, col in enumerate(y_cols):
                ax.bar(x + i*width, df[col], width, label=col)
            ax.set_xticks(x + width * (len(y_cols) - 1) / 2)
            ax.set_xticklabels(df[x_col])
            ax.legend()
            
        ax.set_xlabel(x_col)
        ax.set_title(title or f"Bar Chart by {x_col}")
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        return fig

    @staticmethod
    def plot_bar_plotly(df: pd.DataFrame, x_col: str, y_cols: list, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Bar Chart"""
        if color_col:
            fig = px.bar(df, x=x_col, y=y_cols[0], color=color_col, title=title or "Bar Chart", 
                        color_discrete_sequence=color_scheme)
        else:
            fig = px.bar(df, x=x_col, y=y_cols, title=title or "Bar Chart", barmode='group',
                        color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_line_plotly(df: pd.DataFrame, x_col: str, y_cols: list, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Line Chart"""
        fig = px.line(df, x=x_col, y=y_cols, color=color_col, title=title or "Line Chart", markers=True,
                     color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_pie_plotly(df: pd.DataFrame, name_col: str, value_col: str, title: str = None, color_scheme: list = None):
        """Plotly Pie Chart"""
        fig = px.pie(df, names=name_col, values=value_col, title=title or "Pie Chart",
                    color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_scatter_plotly(df: pd.DataFrame, x_col: str, y_col: str, color_col: str = None, size_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Scatter Chart"""
        fig = px.scatter(df, x=x_col, y=y_col, color=color_col, size=size_col, title=title or "Scatter Plot",
                        color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_heatmap_plotly(df: pd.DataFrame, x_col: str, y_col: str, val_col: str, title: str = None, color_scale: str = None):
        """Plotly Heatmap"""
        pivot_df = df.pivot_table(index=y_col, columns=x_col, values=val_col, aggfunc='sum').fillna(0)
        fig = px.imshow(pivot_df, title=title or "Heatmap", color_continuous_scale=color_scale)
        return fig

    @staticmethod
    def plot_area_plotly(df: pd.DataFrame, x_col: str, y_cols: list, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Area Chart"""
        fig = px.area(df, x=x_col, y=y_cols, color=color_col, title=title or "Area Chart",
                     color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_radar_plotly(df: pd.DataFrame, r_col: str, theta_col: str, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Radar Chart"""
        fig = px.line_polar(df, r=r_col, theta=theta_col, color=color_col, line_close=True, title=title or "Radar Chart",
                           color_discrete_sequence=color_scheme)
        fig.update_traces(fill='toself')
        return fig

    @staticmethod
    def plot_funnel_plotly(df: pd.DataFrame, stage_col: str, value_col: str, title: str = None, color_scheme: list = None):
        """Plotly Funnel Chart"""
        fig = px.funnel(df, x=value_col, y=stage_col, title=title or "Funnel Chart",
                       color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_gauge_plotly(value: float, title: str = None, min_val=0, max_val=100):
        """Plotly Gauge Chart"""
        fig = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = value,
            title = {'text': title or "Gauge"},
            gauge = {'axis': {'range': [min_val, max_val]}}
        ))
        return fig

    @staticmethod
    def plot_treemap_plotly(df: pd.DataFrame, path_cols: list, value_col: str, title: str = None, color_scheme: list = None):
        """Plotly Treemap"""
        fig = px.treemap(df, path=path_cols, values=value_col, title=title or "Treemap",
                        color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_sankey_plotly(df: pd.DataFrame, src_col: str, target_col: str, value_col: str, title: str = None, color_scheme: list = None):
        """Plotly Sankey Diagram (Simplified wrapper)"""
        labels = list(pd.concat([df[src_col], df[target_col]]).unique())
        label_map = {label: i for i, label in enumerate(labels)}
        
        source = df[src_col].map(label_map).tolist()
        target = df[target_col].map(label_map).tolist()
        value = df[value_col].tolist()
        
        # Use color scheme for nodes if provided
        node_colors = color_scheme[:len(labels)] if color_scheme else ["#636EFA"] * len(labels)
        
        fig = go.Figure(data=[go.Sankey(
            node = dict(
                pad = 15,
                thickness = 20,
                line = dict(color = "black", width = 0.5),
                label = labels,
                color = node_colors
            ),
            link = dict(
                source = source,
                target = target,
                value = value
            ))])
        
        fig.update_layout(title_text=title or "Sankey Diagram", font_size=10)
        return fig

    @staticmethod
    def plot_box_plotly(df: pd.DataFrame, y_col: str, x_col: str = None, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Box Plot"""
        fig = px.box(df, y=y_col, x=x_col, color=color_col, points="all", title=title or f"Box Plot of {y_col}",
                    color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_histogram_plotly(df: pd.DataFrame, x_col: str, color_col: str = None, n_bins: int = None, title: str = None, color_scheme: list = None):
        """Plotly Histogram"""
        fig = px.histogram(df, x=x_col, color=color_col, nbins=n_bins, marginal="rug", title=title or f"Distribution of {x_col}",
                          color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_violin_plotly(df: pd.DataFrame, y_col: str, x_col: str = None, color_col: str = None, title: str = None, color_scheme: list = None):
        """Plotly Violin Plot"""
        fig = px.violin(df, y=y_col, x=x_col, color=color_col, box=True, points="all", title=title or f"Violin Plot of {y_col}",
                       color_discrete_sequence=color_scheme)
        return fig

    @staticmethod
    def plot_sunburst_plotly(df: pd.DataFrame, path_cols: list, value_col: str, title: str = None, color_scheme: list = None):
        """Plotly Sunburst Chart"""
        fig = px.sunburst(df, path=path_cols, values=value_col, title=title or "Sunburst Chart",
                         color_discrete_sequence=color_scheme)
        return fig
