import asyncio
import json
import os
from collections import Counter
from typing import List, Dict

from supabase import create_client, Client
from openai import AsyncOpenAI
from dotenv import load_dotenv


def setup_clients() -> tuple[Client, AsyncOpenAI]:
    """Setup Supabase and OpenAI clients from environment variables."""
    load_dotenv()

    # Supabase connection
    supabase_url = os.environ.get("SUPABASE_PROJECT_URL")
    supabase_key = os.environ.get("SUPABASE_SECRET_KEY")

    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_PROJECT_URL and SUPABASE_SECRET_KEY must be set in .env")

    supabase = create_client(supabase_url, supabase_key)

    # OpenAI client
    openai_key = os.environ.get("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY must be set in .env")

    openai_client = AsyncOpenAI(api_key=openai_key)

    return supabase, openai_client


def fetch_onboarding_meetings(supabase: Client) -> List[Dict]:
    """Fetch 50 most recent meetings with titles starting with '[02]'."""
    try:
        response = supabase.table("meetings").select("id, title, transcription, created_at").ilike("title", "[02]%").order("created_at", desc=True).limit(200).execute()
        return response.data
    except Exception as e:
        print(f"Error fetching meetings: {e}")
        return []


async def normalize_similar_questions(openai_client: AsyncOpenAI, questions_list: List[str]) -> List[str]:
    """Use LLM to normalize and group similar questions."""
    if not questions_list or len(questions_list) <= 1:
        return questions_list

    try:
        questions_text = "\n".join([f"{i+1}. {q}" for i, q in enumerate(questions_list)])

        prompt = f"""Analise esta lista de perguntas sobre Zoppy e AGRUPE perguntas similares.

Perguntas:
{questions_text}

Regras:
- Agrupe perguntas com mesmo significado
- Use a versão mais clara e natural
- Mantenha apenas UMA versão de cada pergunta similar
- Não invente novas perguntas

Exemplos de agrupamento:
- "Qual o procedimento para onboarding?" + "Qual o processo de onboarding?" = "Como funciona o processo de onboarding da Zoppy?"
- "Como é a cobrança?" + "Como funciona o billing?" = "Como funciona a cobrança da Zoppy?"

Retorne JSON: {{"perguntas_normalizadas": ["pergunta1", "pergunta2"]}}"""

        response = await openai_client.chat.completions.create(
            model="gpt-4.1-nano",
            messages=[
                {"role": "system", "content": "Você é um especialista em normalização de perguntas. Agrupe perguntas similares de forma inteligente."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.1
        )

        result = json.loads(response.choices[0].message.content)
        return result.get("perguntas_normalizadas", questions_list)

    except Exception as e:
        print(f"Error normalizing questions: {e}")
        return questions_list


async def extract_questions_from_transcription(openai_client: AsyncOpenAI, transcription: str, meeting_id: int) -> List[Dict]:
    """Extract Zoppy-specific questions with context from transcription."""
    try:
        prompt = """Extraia APENAS perguntas dos CLIENTES sobre a PLATAFORMA ZOPPY CRM e AGRUPE perguntas similares.

ZOPPY É UM CRM PARA VAREJO QUE INCLUI:
- CRM e gestão de vendas
- Marketing e campanhas
- Mensageria: Email, WhatsApp, SMS
- Automações de marketing
- Relatórios e dashboards
- Integrações
- Preços e planos
- Onboarding e implementação

INCLUIR PERGUNTAS SOBRE ZOPPY:
✅ Funcionalidades (CRM, vendas, relatórios)
✅ Marketing e campanhas
✅ Configuração (email, WhatsApp, SMS)
✅ Automações
✅ Preços, planos, custos
✅ Integrações
✅ Onboarding e implementação

EXCLUIR:
❌ Perguntas genéricas ("Tem dúvida?", "Entendeu?", "Certo?", "Alguma pergunta?")
❌ Assuntos não relacionados à Zoppy
❌ Perguntas do facilitador/consultor

IMPORTANTE - AGRUPAR PERGUNTAS SIMILARES:
- "Qual o procedimento para onboarding?" + "Qual o processo de onboarding?" = UMA pergunta
- "Como funciona a cobrança?" + "Como é o billing?" = UMA pergunta
- "Como configurar WhatsApp?" + "Como integrar WhatsApp?" = UMA pergunta

Use sempre a versão mais clara e natural da pergunta.

Output JSON: {
  "perguntas_zoppy": [
    {
      "pergunta": "Como funciona o processo de onboarding da Zoppy?",
      "contexto": "Durante explicação da implementação"
    }
  ]
}"""

        response = await openai_client.chat.completions.create(
            model="gpt-4.1-nano",
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Transcrição da reunião:\n\n{transcription}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.1
        )

        result = json.loads(response.choices[0].message.content)
        return result.get("perguntas_zoppy", [])

    except Exception as e:
        print(f"Error processing meeting {meeting_id}: {e}")
        return []

async def process_all_meetings(openai_client: AsyncOpenAI, meetings: List[Dict]) -> Dict:
    """Process all meetings in parallel to extract Zoppy questions."""
    print(f"Processing {len(meetings)} meetings...")

    tasks = [
        extract_questions_from_transcription(
            openai_client,
            meeting["transcription"],
            meeting["id"]
        )
        for meeting in meetings if meeting.get("transcription")
    ]

    # Execute all tasks in parallel
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Count successful vs failed processing
    successful_meetings = 0
    failed_meetings = 0
    all_questions_with_context = []

    for i, result in enumerate(results):
        if isinstance(result, Exception):
            failed_meetings += 1
            print(f"Failed to process meeting {meetings[i]['id']}: {result}")
        else:
            successful_meetings += 1
            all_questions_with_context.extend(result)

    return {
        "total_meetings": len(meetings),
        "successful_meetings": successful_meetings,
        "failed_meetings": failed_meetings,
        "all_questions_with_context": all_questions_with_context
    }


def create_ranking(processing_results: Dict) -> Dict:
    """Create ranking of Zoppy questions by frequency with context and categories."""
    all_questions_with_context = processing_results["all_questions_with_context"]

    # Group questions and collect contexts (without categories)
    question_data = {}

    for item in all_questions_with_context:
        question = item["pergunta"]
        context = item["contexto"]

        if question not in question_data:
            question_data[question] = {
                "count": 0,
                "contexts": []
            }

        question_data[question]["count"] += 1
        question_data[question]["contexts"].append(context)

    # Create ranking
    total_meetings = processing_results["successful_meetings"]
    ranking = []

    for question, data in sorted(question_data.items(), key=lambda x: x[1]["count"], reverse=True):
        percentage = (data["count"] / total_meetings * 100) if total_meetings > 0 else 0

        # Get most common contexts (limit to 3)
        context_counter = Counter(data["contexts"])
        top_contexts = [ctx for ctx, _ in context_counter.most_common(3)]

        ranking.append({
            "pergunta": question,
            "count": data["count"],
            "percent": f"{percentage:.1f}%",
            "contextos_frequentes": top_contexts
        })

    return {
        "total_reunioes_processadas": processing_results["successful_meetings"],
        "reunioes_com_erro": processing_results["failed_meetings"],
        "total_perguntas_unicas": len(question_data),
        "ranking": ranking
    }

async def main():
    """Main function to orchestrate the entire process."""
    try:
        supabase, openai_client = setup_clients()
        print("✅ Clients setup successful")

        meetings = fetch_onboarding_meetings(supabase)
        print(f"✅ Found {len(meetings)} onboarding meetings")

        if not meetings:
            print("❌ No meetings found with title starting '[02]'")
            return

        processing_results = await process_all_meetings(openai_client, meetings)
        print(f"✅ Processed {processing_results['successful_meetings']} meetings successfully")

        # Normalize similar questions with improved AI mapping
        all_questions_with_context = processing_results["all_questions_with_context"]
        if all_questions_with_context:
            print(f"🤖 Normalizing {len(all_questions_with_context)} questions...")
            normalized_questions = await normalize_similar_questions(openai_client, all_questions_with_context)
            processing_results["all_questions_with_context"] = normalized_questions

        final_ranking = create_ranking(processing_results)

        os.makedirs("output", exist_ok=True)
        with open("output/ranking_duvidas.json", "w", encoding="utf-8") as f:
            json.dump(final_ranking, f, ensure_ascii=False, indent=2)

        print("✅ Results saved to output/ranking_duvidas.json")
        print("📊 Top 10 most common Zoppy questions:")

        for i, item in enumerate(final_ranking["ranking"][:10], 1):
            print(f"{i}. {item['pergunta']} ({item['count']} vezes - {item['percent']})")
            if item['contextos_frequentes']:
                print(f"   Contextos: {', '.join(item['contextos_frequentes'][:2])}")
            print()

    except Exception as e:
        print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(main())