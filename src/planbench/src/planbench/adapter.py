"""Generate isolated Harbor tasks from a prepared PlanBench source checkout."""
import json
from pathlib import Path
import shutil

from .dataset import load_tasks
from .oracle import render_answer

OUTPUT_INSTRUCTION = 'Save your final answer in /app/answer.txt. The verifier reads this file.\n\n'


class PlanBenchAdapter:
    def __init__(self, output_dir: Path, limit: int | None = None,
                 overwrite: bool = False, task_ids: list[str] | None = None,
                 *, source_dir: Path, split: str = 'full', optimal_costs: Path | None = None):
        self.output_dir = output_dir
        self.limit = limit
        self.overwrite = overwrite
        self.task_ids = task_ids
        self.source_dir = source_dir
        self.split = split
        self.optimal_costs = optimal_costs

    def run(self) -> None:
        tasks = load_tasks(self.source_dir, self.split)
        if self.task_ids:
            requested = set(self.task_ids)
            missing = requested - {task.task_id for task in tasks}
            if missing:
                raise ValueError(f'Unknown task IDs: {sorted(missing)}')
            tasks = [task for task in tasks if task.task_id in requested]
        if self.limit is not None:
            if self.limit < 0:
                raise ValueError('--limit must be nonnegative')
            tasks = tasks[:self.limit]
        costs = {}
        if self.optimal_costs:
            costs = {(r['domain'], r['instance_id']): r['optimal_cost']
                     for r in json.loads(self.optimal_costs.read_text())['records']}
        template = Path(__file__).parent / 'task-template'
        upstream = self.source_dir / 'plan-bench'
        for task in tasks:
            destination = self.output_dir / task.task_id
            if destination.exists() and not self.overwrite:
                raise FileExistsError(destination)
            answer = render_answer(task.category, task.instance, task.config)
            metadata = dict(category=task.category, instance=task.instance, config=task.config)
            if 'optimality' in task.category:
                metadata['optimal_cost'] = costs[(task.domain, task.instance['instance_id'])]
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(template, destination)
            config = (template / 'task.toml').read_text()
            for key, value in dict(task_id=task.task_id, domain=task.domain, category=task.category).items():
                config = config.replace('{'+key+'}', value)
            (destination / 'task.toml').write_text(config)
            (destination / 'instruction.md').write_text(OUTPUT_INSTRUCTION + task.prompt)
            (destination / 'solution/answer.txt').write_text(answer)
            tests = destination / 'tests'
            (tests / 'task.json').write_text(json.dumps(metadata, indent=2)+'\n')
            shutil.copyfile(task.domain_path, tests / 'domain.pddl')
            shutil.copyfile(task.problem_path, tests / 'instance.pddl')
            shutil.copyfile(upstream / 'utils/text_to_pddl.py', tests / 'text_to_pddl.py')
            shutil.copyfile(upstream / 'response_evaluation.py', tests / 'response_evaluation.py')
            shutil.copytree(upstream / 'model_parser', tests / 'model_parser', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        print(f'Generated {len(tasks)} PlanBench tasks in {self.output_dir}')
