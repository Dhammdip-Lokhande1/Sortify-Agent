import os
import tempfile
import asyncio
from pathlib import Path
import pytest
from unittest.mock import patch, MagicMock

from backend.agents_orchestrator import run_organization_flow, _heuristic_critic_review, _heuristic_proposal

@pytest.mark.asyncio
async def test_run_organization_flow_heuristic_fallback():
    """
    Test that the flow runs successfully using heuristic fallbacks when Ollama is offline.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create dummy files of two project themes
        f_atlas1 = Path(root) / "atlas_brief.txt"
        f_atlas1.write_text("Marketing guidelines for Project Atlas campaign.")
        
        f_atlas2 = Path(root) / "atlas_logo.png"
        f_atlas2.write_text("image dummy bytes")
        
        f_etl1 = Path(root) / "pipeline.py"
        f_etl1.write_text("import os\ndef run():\n    pass")
        
        # Force Ollama to be offline (returning None for model check)
        with patch("backend.agents_orchestrator._get_ollama_model", return_value=None):
            progress_updates = []
            
            def cb(stage, msg, progress):
                progress_updates.append((stage, progress))
                
            res = await run_organization_flow(root, root, progress_callback=cb)
            
            # Assertions
            assert res["ollama_used"] is False
            assert "plan_id" in res
            assert "integrity_hash" in res
            assert len(res["clusters"]) > 0
            
            # Verify progress callback was triggered
            assert any(stage == "scanning" for stage, _ in progress_updates)
            assert any(stage == "finishing" for stage, _ in progress_updates)
            
            # Verify cluster details
            for cluster in res["clusters"]:
                assert "name" in cluster
                assert "rationale" in cluster
                assert "files" in cluster
                assert "confidence" in cluster


@pytest.mark.asyncio
async def test_run_organization_flow_with_misfit_detection():
    """
    Test that the Critic fallback identifies misfit files correctly.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create a cluster where 4 files are Python files, and 1 file is a PDF (differing extension)
        # This will trigger the Critic's outlier/mismatch extension rules.
        f1 = Path(root) / "etl_pipeline.py"
        f1.touch()
        f2 = Path(root) / "etl_utils.py"
        f2.touch()
        f3 = Path(root) / "etl_helpers.py"
        f3.touch()
        f4 = Path(root) / "etl_main.py"
        f4.touch()
        f_misfit = Path(root) / "etl_report.pdf"
        f_misfit.touch()
        
        mock_evidence = [
            {
                "cluster_id": 1,
                "is_misc": False,
                "files": [
                    {"path": str(f1), "filename": f1.name, "file_type": "code", "size_bytes": 0},
                    {"path": str(f2), "filename": f2.name, "file_type": "code", "size_bytes": 0},
                    {"path": str(f3), "filename": f3.name, "file_type": "code", "size_bytes": 0},
                    {"path": str(f4), "filename": f4.name, "file_type": "code", "size_bytes": 0},
                    {"path": str(f_misfit), "filename": f_misfit.name, "file_type": "document", "size_bytes": 0},
                ],
                "dominant_extensions": [".py", ".pdf"],
                "common_keywords": ["etl"],
                "average_similarity": 0.5,
            }
        ]
        
        with patch("backend.agents_orchestrator._get_ollama_model", return_value=None), \
             patch("backend.agents_orchestrator.analyze_semantic_clusters", return_value=mock_evidence):
            res = await run_organization_flow(root, root)
            
            # Check if misfit is flagged
            misfits_flagged = []
            for cluster in res["clusters"]:
                for file_entry in cluster["files"]:
                    if file_entry["is_misfit"]:
                        misfits_flagged.append(file_entry["path"])
            
            # Since 80% of files in the cluster are .py and 1 is .pdf, the PDF file should be flagged as misfit
            assert len(misfits_flagged) == 1
            assert Path(misfits_flagged[0]).suffix == ".pdf"



@pytest.mark.asyncio
async def test_run_organization_flow_mocked_agent_flow():
    """
    Test that the ADK Agent-based flow path executes successfully when Ollama is online.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        f1 = Path(root) / "atlas_brief.txt"
        f1.touch()
        
        # Mock LLM and Runner behavior
        mock_model = MagicMock()
        mock_organizer = MagicMock()
        mock_critic = MagicMock()
        mock_planner = MagicMock()
        mock_safety = MagicMock()
        
        # Critic response
        critic_resp = '{"cluster_id": 1, "confidence": 0.9, "potential_misfits": [], "concerns": [], "recommendation": "approve"}'
        # Planner response
        planner_resp = '{"folder_name": "Project_Atlas", "rationale": "Project Atlas marketing materials"}'
        # Safety response
        safety_resp = '{"risk_status": "SAFE", "warnings": [], "blocked_actions": []}'
        
        with patch("backend.agents_orchestrator._get_ollama_model", return_value="llama3.2"), \
             patch("backend.agents_orchestrator.LiteLlm", return_value=mock_model), \
             patch("backend.agents_orchestrator.Agent", side_effect=[mock_critic, mock_planner, mock_safety, mock_organizer, mock_critic]), \
             patch("backend.agents_orchestrator._ollama_generate", side_effect=[critic_resp, planner_resp]), \
             patch("google.adk.runners.InMemoryRunner.run_debug") as mock_run_debug:
            
            # Setup sequential return values for different agents
            mock_run_debug.side_effect = [critic_resp, planner_resp, safety_resp]
            
            res = await run_organization_flow(root, root)
            
            assert res["ollama_used"] is True
            assert len(res["clusters"]) > 0
            assert res["clusters"][0]["name"] == "Project_Atlas"
            assert res["safety"]["risk_status"] == "SAFE"
