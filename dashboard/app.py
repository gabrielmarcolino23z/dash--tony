import streamlit as st
import json
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import os

# Configuração da página
st.set_page_config(
    page_title="Análise de Dúvidas do Onboarding Zoppy",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS simples
st.markdown("""
<style>
    .main > div {
        padding-top: 2rem;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 2px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        padding-left: 20px;
        padding-right: 20px;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data
def load_data():
    """Carrega e processa os dados do arquivo JSON."""
    try:
        # Construir caminho robusto para o arquivo JSON
        current_dir = os.path.dirname(os.path.abspath(__file__))
        json_path = os.path.join(current_dir, '..', 'output', 'result_final.json')

        # Verificar se arquivo existe
        if not os.path.exists(json_path):
            st.error(f"Arquivo não encontrado: {json_path}")
            return None, None

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Criar DataFrame para facilitar análises
        df = pd.DataFrame(data)

        # Calcular percentuais simples
        total_questions = df['count_total'].sum()
        df['percentage'] = (df['count_total'] / total_questions * 100).round(1)

        # Ordenar por quantidade (decrescente)
        df = df.sort_values('count_total', ascending=False).reset_index(drop=True)

        return df, total_questions
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        return None, None

def create_simple_bar_chart(df):
    """Cria gráfico de barras simples."""
    fig = px.bar(
        df,
        x='count_total',
        y='tema',
        orientation='h',
        title="Quantidade de Dúvidas por Tema"
    )

    fig.update_layout(
        height=600,
        yaxis={'categoryorder':'total ascending'},
        xaxis_title="Número de Dúvidas",
        yaxis_title="Temas",
        showlegend=False
    )

    return fig

def main():
    # Carregar dados
    df, total_questions = load_data()

    if df is None:
        st.error("Não foi possível carregar os dados. Verifique se o arquivo 'output/result_final.json' existe.")
        return

    # Título principal
    st.title("Análise de Dúvidas do Onboarding Zoppy")
    st.markdown("Dashboard para visualização de dados coletados")

    # Tabs principais
    tab1, tab2, tab3 = st.tabs(["Visão Geral", "Detalhamento por Tema", "Dados Completos"])

    with tab1:
        st.header("Visão Geral")

        # Métricas básicas
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                label="Total de Perguntas",
                value=f"{total_questions:,}"
            )

        with col2:
            st.metric(
                label="Total de Temas",
                value=len(df)
            )

        with col3:
            st.metric(
                label="Maior Concentração",
                value=f"{df.iloc[0]['percentage']:.1f}%"
            )

        st.markdown("---")

        # Gráfico principal
        fig_bar = create_simple_bar_chart(df)
        st.plotly_chart(fig_bar, use_container_width=True)

        # Tabela resumo
        st.subheader("Resumo por Tema")
        summary_df = df[['tema', 'count_total', 'percentage']].copy()
        summary_df.columns = ['Tema', 'Quantidade de Dúvidas', '% do Total']
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

    with tab2:
        st.header("Detalhamento por Tema")

        # Seletor de tema
        selected_theme = st.selectbox(
            "Selecione um tema:",
            df['tema'].tolist()
        )

        # Dados do tema selecionado
        theme_data = df[df['tema'] == selected_theme].iloc[0]

        # Informações básicas
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Quantidade de Dúvidas", theme_data['count_total'])
        with col2:
            st.metric("% do Total", f"{theme_data['percentage']:.1f}%")
        with col3:
            st.metric("Posição no Ranking", df[df['tema'] == selected_theme].index[0] + 1)

        st.markdown("---")

        # Pergunta normalizada
        st.subheader("Pergunta Normalizada")
        st.write(theme_data['pergunta_unica'])

        # Análise do agrupamento
        st.subheader("Contexto do Agrupamento")
        st.write(theme_data['reflexao_agrupamento'])

        # Contextos frequentes
        st.subheader("Contextos Onde Surgem as Dúvidas")
        for i, contexto in enumerate(theme_data['contextos_frequentes'], 1):
            st.write(f"{i}. {contexto}")

        # Lista completa de perguntas
        st.subheader(f"Lista Completa das Perguntas ({len(theme_data['perguntas_agrupadas'])} total)")

        # Mostrar em colunas para melhor visualização
        perguntas = theme_data['perguntas_agrupadas']

        # Dividir em chunks para exibir em colunas
        chunk_size = 10
        chunks = [perguntas[i:i + chunk_size] for i in range(0, len(perguntas), chunk_size)]

        for chunk_idx, chunk in enumerate(chunks):
            with st.expander(f"Perguntas {chunk_idx * chunk_size + 1} - {chunk_idx * chunk_size + len(chunk)}"):
                for i, pergunta in enumerate(chunk, start=chunk_idx * chunk_size + 1):
                    st.write(f"{i}. {pergunta}")

    with tab3:
        st.header("Dados Completos")

        # Filtros simples
        st.subheader("Filtros")
        col1, col2 = st.columns(2)

        with col1:
            min_questions = st.number_input(
                "Mínimo de perguntas por tema:",
                min_value=1,
                max_value=int(df['count_total'].max()),
                value=1
            )

        with col2:
            max_themes = st.number_input(
                "Máximo de temas para exibir:",
                min_value=1,
                max_value=len(df),
                value=len(df)
            )

        # Aplicar filtros
        filtered_df = df[df['count_total'] >= min_questions].head(max_themes)

        st.markdown("---")

        # Estatísticas dos dados filtrados
        st.subheader("Estatísticas dos Dados Filtrados")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Temas Exibidos", len(filtered_df))
        with col2:
            st.metric("Total de Dúvidas", filtered_df['count_total'].sum())
        with col3:
            st.metric("% do Total Geral", f"{(filtered_df['count_total'].sum() / total_questions * 100):.1f}%")
        with col4:
            st.metric("Média por Tema", f"{filtered_df['count_total'].mean():.1f}")

        # Tabela detalhada
        st.subheader("Tabela Detalhada")

        # Preparar dados para exibição
        display_df = filtered_df[['tema', 'pergunta_unica', 'count_total', 'percentage']].copy()
        display_df.columns = ['Tema', 'Pergunta Normalizada', 'Quantidade', '% Total']

        st.dataframe(display_df, use_container_width=True, hide_index=True)

        # Botão para download
        st.subheader("Exportar Dados")

        # Preparar CSV
        csv_data = filtered_df.to_csv(index=False, encoding='utf-8')

        st.download_button(
            label="Baixar dados filtrados (CSV)",
            data=csv_data,
            file_name=f"analise_duvidas_onboarding_{min_questions}min.csv",
            mime="text/csv"
        )

        # Resumo final
        st.markdown("---")
        st.subheader("Resumo dos Dados")

        st.markdown(f"""
        **Dados carregados:**
        - Total de temas identificados: {len(df)}
        - Total de perguntas coletadas: {total_questions:,}
        - Tema com mais dúvidas: {df.iloc[0]['tema']} ({df.iloc[0]['count_total']} perguntas)
        - Concentração nos top 3 temas: {df.head(3)['percentage'].sum():.1f}%
        - Concentração nos top 5 temas: {df.head(5)['percentage'].sum():.1f}%
        """)

if __name__ == "__main__":
    main()