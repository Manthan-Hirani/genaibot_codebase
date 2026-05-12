import os
import sys
from langchain_chroma import Chroma
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

# from langchain_core.runnables import RunnableParallel, RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from dotenv import load_dotenv, find_dotenv
import chromadb
import chromadb.utils.embedding_functions as chroma_ef
import pandas as pd
import re
from langchain.retrievers.multi_query import MultiQueryRetriever



sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import utils.print_utils as prnt
from src.logger import print_and_log
from constants.prompts import rag_prompt, custom_retriever_prompt


_ = load_dotenv(find_dotenv())

openai_api_key = os.getenv("OPENAI_API_KEY")
llm = ChatOpenAI(temperature=0, model="gpt-4.1-2025-04-14", api_key=openai_api_key)

openai_embeddings = OpenAIEmbeddings(
    model="text-embedding-3-large", api_key=openai_api_key
)
openai_ef = chroma_ef.OpenAIEmbeddingFunction(
    api_key=openai_api_key, model_name="text-embedding-3-large"
)

# DEFAULT_PERSIST_DIR = str(os.path.join(curr_dir, "..", "chroma_db"))

def load_vectordb_with_verification(collection_name, embedding_function):
    curr_dir = os.path.dirname(__file__)
    # DEFAULT_PERSIST_DIR = str(os.path.join(curr_dir, "..", "test_db"))
    DEFAULT_PERSIST_DIR = os.getenv("DEFAULT_PERSIST_DIR_CHROMA",str(os.path.join(curr_dir, "..", "test_db")))  
    print(f"DEFAULT_PERSIST_DIR = {DEFAULT_PERSIST_DIR}")
    chromadb_client = chromadb.PersistentClient(path=DEFAULT_PERSIST_DIR)

    try:
        vectordb = Chroma(
            client=chromadb_client,
            persist_directory=DEFAULT_PERSIST_DIR,
            collection_name=collection_name,
            embedding_function=embedding_function,
        )
        
        # Simple verification - try to count documents
        doc_count = vectordb._collection.count()
        
        if doc_count == 0:
            print(f"⚠️  ChromaDB loaded but collection '{collection_name}' is empty")
        else:
            print(f"✅ ChromaDB loaded successfully with {doc_count} documents")
            
        return vectordb
        
    except Exception as e:
        print(f"❌ ChromaDB loading failed: {type(e).__name__}: {str(e)}")
        return None


def load_vectordb(collection_name, embedding_function):
    curr_dir = os.path.dirname(__file__)
    DEFAULT_PERSIST_DIR = str(os.path.join(curr_dir, "..", "test_db"))
    #DEFAULT_PERSIST_DIR = r"/mnt/c/BirlaNest Projects/genaibot/app/test_db"
    print(f"DEFAULT_PERSIST_DIR = {DEFAULT_PERSIST_DIR}")
    chromadb_client = chromadb.PersistentClient(path=DEFAULT_PERSIST_DIR)

    return Chroma(
        client=chromadb_client,
        persist_directory=DEFAULT_PERSIST_DIR,
        collection_name=collection_name,
        embedding_function=embedding_function,
    )


def retrieve_docs(vectordb, query: str, debug: bool = False):
    """
    Given a query, retrieve the documents with the closest embeddings.
    """
    retriever = vectordb.as_retriever(
        search_type="mmr", search_kwargs={"k": 5, "fetch_k": 10}
    )
    print(f"going to retrieve relevant docs based on the query = {query} ")


    relevant_docs = retriever.invoke(query)

    if debug:
        for i, doc in enumerate(relevant_docs):
            prnt.prLightPurple(f"{'-' * 10}\nDocument {i} ({doc.metadata})\n")
            print_and_log(f"{doc.page_content}")

    return relevant_docs


def rag_chroma_without_history(
    query: list[str],
    collection_name: str = "ckbh",
    embedding_function=openai_ef,
):
    """
    Query a vector db to fetch the most relevant documents and answer a query based on those using an LLM.
    Use ChromaDB methods for retrieval.
    """
    prnt.prPurple("Running RAG pipeline with Chroma methods")

    global chromadb_client

    collection = chromadb_client.get_collection(
        name=collection_name, embedding_function=embedding_function
    )
    
    print(f"going to retrieve relevant docs from chromadb collection {collection_name} based on the query = {query} ")

    query_results = collection.query(
        query_texts=[query],
        n_results=10,
        include=["documents", "metadatas", "distances"],
        # where={"metadata_field": "is_equal_to_this"},
        # where_document={"$contains":"search_string"}
    )

    # prnt.prLightPurple(f"{type(query_results)}, {query_results.keys()}")
    # prnt.prLightPurple(f"Num of query results: {len(query_results)}")
    # print_and_log(f"\n{json.dumps(query_results, indent=2)}")

    # query_results is a dict (keys: ['ids', 'embeddings', 'documents', 'uris', 'data', 'metadatas', 'distances', 'included']) where each key's value is a list of lists, one list for each query.
    relevant_docs = query_results["documents"][0]  # list
    relevant_metadata = query_results["metadatas"][0]  # list
    distances = query_results["distances"][0]  # list

    unique_sources = "Sources:\n" + "\n".join({m["source"] for m in relevant_metadata})
    print_and_log(f"\n{unique_sources}")

    relevant_docs = [re.sub(r"\n{3,}", "\n\n", doc) for doc in relevant_docs]
    for i, doc in enumerate(relevant_docs):
        # doc = re.sub(r"\n{2,}", "\n", doc)
        prnt.prLightPurple(
            f"\n\n-------------\nDocument {i} (Source: {relevant_metadata[i]['source']})\n"
        )
        print_and_log(doc)

    print_and_log(f"\nDistances: {distances}")

    context = "\n\n".join(relevant_docs) + "\n" + unique_sources

    # prnt.prLightPurple(f"\nContext:\n{context}")

    output_parser = StrOutputParser()
    rag_chain = rag_prompt | llm | output_parser
    rag_answer = rag_chain.invoke({"context": context, "question": query})

    # prnt.prLightPurple(f"\nQuestion: {query}")
    # print_and_log(f"RAG answer: {rag_answer}\n")
    prnt.prYellow("RAG answer from chroma:\n")
    print_and_log(f"{rag_answer}\n")



def test_retriever(retriever, test_query="test", max_test_docs=3):
    """Test if retriever can return documents"""
    try:
        print(f"🔍 Testing retriever with query: '{test_query}'")
        test_results = retriever.invoke(test_query)
        
        if not test_results:
            print("❌ Retriever returned no documents")
            return False
        
        print(f"✅ Retriever working - found {len(test_results)} documents")
        
        # Show sample results
        for i, doc in enumerate(test_results[:max_test_docs]):
            print(f"   Doc {i+1}: {doc.page_content[:100]}...")
            print(f"   Metadata: {doc.metadata}")
        
        return True
        
    except Exception as e:
        print(f"❌ Retriever test failed: {str(e)}")
        return False

    
def rag_langchain_without_history(
    query: str,
    doctor_name: str = None,
    hospital_name: str = None,
    speciality_name: str = None,
    patient_number: str = None,
    language: str = "English",
    collection_name: str = "ckbh",
    embedding_function=openai_embeddings,
) -> str:
    """
    Query a vector db to fetch the most relevant documents and answer a query based on those using an LLM.
    Use LangChain methods for retrieval.
    """
    print('Inside rag_langchain_without_history -> am reaching here')

    
    vectordb = load_vectordb_with_verification(
        collection_name=collection_name, embedding_function=embedding_function
    )
    print(f"vectordb loaded: {vectordb}")


    search_params = {
        "k": 5,
        "fetch_k": 15,
    }
   
   
    # retriever = vectordb.as_retriever(search_type="mmr", search_kwargs=search_params)


    # retriver_from_llm = MultiQueryRetriever.from_llm(
    #     retriever=retriever,
    #     llm=llm,
    #     prompt=custom_retriever_prompt,
    # )

    # query_results  = retriver_from_llm.invoke(query)

    # raw_results = retriever.get_relevant_documents(query)

    raw_results = vectordb.similarity_search_with_score(query, k=15)

    # THRESHOLD = 0.78  # adjust based on testing

    # filtered_docs = [(doc, score) for doc, score in raw_results if score >= THRESHOLD]

    # filtered_docs = [(doc, score) for doc, score in raw_results if score <= THRESHOLD]
    filtered_docs = raw_results

    if not filtered_docs:
        print("No relevant documents found. Returning None.")
        filtered_docs = raw_results  

    relevant_docs = [doc.page_content for doc, _ in filtered_docs]
    relevant_metadata = [doc.metadata for doc, _ in filtered_docs]
    

    # Test the retriever
    # if not test_retriever(retriever, query):
    #     return "Error: Retriever is not working properly"

    # relevant_docs = [doc.page_content for doc in query_results]
    # relevant_metadata = [doc.metadata for doc in query_results]
    unique_sources = "Sources:\n" + "\n".join({m["source"] for m in relevant_metadata if "source" in m})
    context = "\n\n".join(relevant_docs)

    

   
    # for i, doc in enumerate(relevant_docs):
    #     prnt.prLightPurple(f"{'-' * 10}\nDocument {i} ({doc.metadata})\n")

    # unique_sources = "Sources:\n" + "\n".join(
    #     {doc.metadata["source"] for doc in relevant_docs}
    # )
    # prnt.prLightPurple(f"--------\n{unique_sources}\n--------")

    # context = (
    #     "\n\n".join([doc.page_content for doc in relevant_docs])
    # )


    output_parser = StrOutputParser()
    print(f"going to call rag llm chain")
    # rag_chain = retrieval | rag_prompt | llm | output_parser
    rag_chain = rag_prompt | llm | output_parser
    rag_answer = rag_chain.invoke({"question": query, "context": context, "language": language})
    # rag_answers = rag_chain.batch(query, config={"max_concurrency": 5})
    # prnt.prLightPurple(f"\nQuestion: {query}")
    prnt.prYellow("\nRAG answer from langchain:\n")
    print_and_log(f"{rag_answer}\n")

    return rag_answer


def test_questions_on_the_go():
    while True:
        question = input("\nQuestion: ")
        if question == "exit":
            break

        prnt.prYellow(f"\nQuestion: {question}\n")
        rag_langchain_without_history(query=question)
        # rag_chroma_without_history(question)


def test_predefined_questions_list():
    RAG_DIR = os.path.join(curr_dir, "..", "rag")
    print(f"RAG_DIR = {RAG_DIR}")
    questions_df = pd.read_csv(os.path.join(RAG_DIR, "questions.csv"))  # , nrows=10)
    questions_df["Answers"] = questions_df["Questions"].apply(
        rag_langchain_without_history
    )
    questions_df.to_csv(os.path.join(RAG_DIR, "answers.csv"), index=False)


if __name__ == "__main__":
    ### --- Answer all the questions in Questions.csv ---
    # test_predefined_questions_list()

    # --- Answer any question that is entered from the terminal ---
    test_questions_on_the_go()
